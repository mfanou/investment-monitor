"""BTC/ETH/SOL relative-strength and liquidity dashboard.

Data sources:
- Binance spot and USD-M perpetual public REST APIs (quotes, daily candles,
  taker buy/sell volume proxies).
- DefiLlama stablecoin charts (USD-pegged circulating supply).
- CoinPaprika global statistics (BTC dominance).
- SoSoValue ETF summary API (optional API key; flows settle T+1).

All market-data observations carry source and retrieval/as-of timestamps.  The
Binance order-flow indicators are exchange-specific proxies, not whole-market
spot or derivatives flow estimates.
"""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import logging
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = ROOT / "data" / "articles.db"

BINANCE_SPOT = "https://api.binance.com"
BINANCE_FUTURES = "https://fapi.binance.com"
DEFILLAMA = "https://stablecoins.llama.fi"
COINPAPRIKA = "https://api.coinpaprika.com/v1"
SOSOVALUE = "https://openapi.sosovalue.com/openapi/v1"

ASSETS = {
    "BTC": {"symbol": "BTCUSDT"},
    "ETH": {"symbol": "ETHUSDT"},
    "SOL": {"symbol": "SOLUSDT"},
}

# SoSoValue documents US spot BTC/ETH ETF coverage and HK BTC/ETH/SOL coverage.
# Keep the country market explicit: these flows are not directly comparable.
ETF_MARKETS = {"BTC": "US", "ETH": "US", "SOL": "HK"}
USER_AGENT = "InvestmentMonitor/1.0 (+crypto-liquidity-dashboard)"
LOGGER = logging.getLogger(__name__)


class DataUnavailable(RuntimeError):
    """Raised when a data source does not return a usable observation."""


def utc_iso(timestamp: Optional[float] = None) -> str:
    dt = datetime.fromtimestamp(timestamp, timezone.utc) if timestamp is not None else datetime.now(timezone.utc)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso_utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def http_json(url: str, headers: Optional[dict[str, str]] = None, timeout: int = 20) -> Any:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    request = Request(url, headers=request_headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except (HTTPError, URLError, TimeoutError) as exc:
        raise DataUnavailable(f"HTTP request failed: {exc}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DataUnavailable("Data source returned invalid JSON") from exc


def pct_change(current: Optional[float], previous: Optional[float]) -> Optional[float]:
    if current is None or previous is None or previous == 0:
        return None
    return (current / previous - 1.0) * 100.0


def relative_return(asset_return: Optional[float], benchmark_return: Optional[float]) -> Optional[float]:
    """Return of an asset/benchmark ratio, rather than a simple return spread."""
    if asset_return is None or benchmark_return is None or (1.0 + benchmark_return / 100.0) == 0:
        return None
    return ((1.0 + asset_return / 100.0) / (1.0 + benchmark_return / 100.0) - 1.0) * 100.0


def _direction_signal(value: Optional[float], deadband: float) -> Optional[float]:
    if value is None:
        return None
    return 1.0 if value > deadband else (-1.0 if value < -deadband else 0.0)


def calculate_liquidity_regime(snapshot: dict[str, Any], history: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    """Transparent direction-only liquidity composite; no trade signals."""
    history = history or []
    components: dict[str, dict[str, Any]] = {}
    stable = snapshot.get("stablecoins") or {}
    vals = [_direction_signal(stable.get(k), 0.5) for k in ("change_30d_pct", "change_90d_pct")]
    vals = [v for v in vals if v is not None]
    components["stablecoin_supply"] = {"weight": 25, "score": sum(vals)/len(vals) if vals else None, "observations": len(vals), "detail": "30D/90D; ±0.5% deadband"}

    etf = snapshot.get("etf_flows") or {}
    vals, detail = [], []
    for asset in ("BTC", "ETH"):
        row = etf.get(asset) or {}
        for key, label in (("latest_20_sessions", "20S"), ("latest_60_sessions", "60S")):
            amount = (row.get(key) or {}).get("net_flow_usd")
            if amount is not None:
                vals.append(_direction_signal(float(amount), 1.0))
                detail.append(asset + " " + label + ": " + str(round(float(amount))) + " USD")
    vals = [v for v in vals if v is not None]
    components["us_spot_etf_flows"] = {"weight": 25, "score": sum(vals)/len(vals) if vals else None, "observations": len(vals), "detail": "; ".join(detail) if detail else "BTC/ETH US flows unavailable; SOL HK excluded"}

    dominance = (snapshot.get("btc_dominance") or {}).get("dominance_pct")
    vals, detail = [], []
    for days in (7, 30):
        delta = historical_delta(history, "btc_dominance_pct", dominance, days)
        if delta:
            vals.append(_direction_signal(-delta["absolute_change"], 0.25))
            detail.append(str(days) + "D delta " + format(delta["absolute_change"], "+.2f") + "pp")
    vals = [v for v in vals if v is not None]
    components["btc_dominance"] = {"weight": 20, "score": sum(vals)/len(vals) if vals else None, "observations": len(vals), "detail": "; ".join(detail) if detail else "history unavailable"}

    vals, detail = [], []
    assets = snapshot.get("assets") or {}
    for asset in ("ETH", "SOL"):
        relative = (assets.get(asset) or {}).get("relative_strength_vs_btc_pct") or {}
        for period in ("30d", "90d"):
            value = relative.get(period)
            if value is not None:
                vals.append(_direction_signal(value, 1.0))
                detail.append(asset + "/" + period + ": " + format(value, "+.2f") + "%")
    components["altcoin_relative_strength"] = {"weight": 30, "score": sum(vals)/len(vals) if vals else None, "observations": len(vals), "detail": "; ".join(detail) if detail else "ETH/SOL BTC-relative returns unavailable"}

    expected_observations = {"stablecoin_supply": 2, "us_spot_etf_flows": 4, "btc_dominance": 2, "altcoin_relative_strength": 4}
    effective_weights = {}
    for name, component in components.items():
        observed = min(component["observations"] / expected_observations[name], 1.0)
        effective_weights[name] = component["weight"] * observed if component["score"] is not None else 0.0
    available = sum(effective_weights.values())
    direction = sum(effective_weights[name] * component["score"] for name, component in components.items() if effective_weights[name] > 0) / available if available else None
    score = 50 + 50*direction if direction is not None else None
    if available < 60 or score is None:
        regime, posture = "INSUFFICIENT DATA", "Do not change DCA pace based on this score."
    elif score <= 30:
        regime, posture = "LIQUIDITY CONTRACTION", "Conserve cash; keep planned baseline DCA."
    elif score >= 70:
        regime, posture = "LIQUIDITY EXPANSION", "Consider measured DCA acceleration; retain reserves."
    else:
        regime, posture = "NEUTRAL / MIXED", "Maintain planned baseline DCA; wait for confirmation."
    return {"score_0_100": round(score, 1) if score is not None else None, "regime": regime, "dca_posture": posture, "coverage_pct": round(available, 1), "components": components, "method": "Direction-only weighted composite; <=30 contraction, >=70 expansion; minimum 60% data coverage."}


def is_fresh(timestamp: Optional[str], max_age_seconds: int = 900) -> bool:
    if not timestamp:
        return False
    try:
        age = (datetime.now(timezone.utc) - parse_iso_utc(timestamp)).total_seconds()
    except (TypeError, ValueError):
        return False
    return -60 <= age <= max_age_seconds


def candle_return(closes: list[float], days: int) -> Optional[float]:
    """Return over a specified number of completed daily bars; no interpolation is used."""
    if len(closes) < days + 1:
        return None
    return pct_change(closes[-1], closes[-(days + 1)])


def taker_imbalance(candles: list[dict[str, Any]], days: int) -> dict[str, Optional[float]]:
    """Calculate signed aggressive-taker imbalance as % of quote volume.

    Binance kline field 10 is taker-buy quote volume and field 7 is total quote
    volume. Approximation: buy volume minus sell volume = 2*buy - total.
    """
    selected = candles[-days:]
    if len(selected) < days:
        return {"net_quote": None, "imbalance_pct": None, "quote_volume": None}
    quote_volume = sum(float(row["quote_volume"]) for row in selected)
    taker_buy_quote = sum(float(row["taker_buy_quote"]) for row in selected)
    if quote_volume <= 0:
        return {"net_quote": None, "imbalance_pct": None, "quote_volume": None}
    net_quote = (2.0 * taker_buy_quote) - quote_volume
    return {
        "net_quote": net_quote,
        "imbalance_pct": (net_quote / quote_volume) * 100.0,
        "quote_volume": quote_volume,
    }


def parse_binance_klines(rows: list[list[Any]], now_ms: Optional[int] = None) -> list[dict[str, Any]]:
    now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    parsed = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 11:
            continue
        try:
            close_time_ms = int(row[6])
            # Exclude the current, still-forming UTC daily candle.
            if close_time_ms > now_ms:
                continue
            parsed.append({
                "open_time_ms": int(row[0]),
                "close_time_ms": close_time_ms,
                "close": float(row[4]),
                "quote_volume": float(row[7]),
                "taker_buy_quote": float(row[10]),
            })
        except (TypeError, ValueError, IndexError):
            continue
    return parsed


def extract_stablecoin_supply(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract USD-pegged circulating supply and 7d/30d/90d changes from DefiLlama."""
    valid = []
    for row in rows:
        total = row.get("totalCirculating") or {}
        value = total.get("peggedUSD") if isinstance(total, dict) else None
        try:
            if value is not None:
                valid.append({"date": int(row["date"]), "supply_usd": float(value)})
        except (KeyError, TypeError, ValueError):
            continue
    valid.sort(key=lambda item: item["date"])
    if not valid:
        raise DataUnavailable("DefiLlama returned no USD-pegged supply observations")
    latest = valid[-1]

    def baseline(days: int) -> Optional[dict[str, Any]]:
        target = latest["date"] - days * 86400
        candidates = [item for item in valid[:-1] if item["date"] <= target]
        if not candidates:
            return None
        chosen = candidates[-1]
        # Avoid using an old baseline when a large part of the window is missing.
        if latest["date"] - chosen["date"] > (days + 3) * 86400:
            return None
        return chosen

    seven = baseline(7)
    thirty = baseline(30)
    ninety = baseline(90)
    return {
        "supply_usd": latest["supply_usd"],
        "as_of": utc_iso(latest["date"]),
        "change_7d_pct": pct_change(latest["supply_usd"], seven["supply_usd"] if seven else None),
        "change_30d_pct": pct_change(latest["supply_usd"], thirty["supply_usd"] if thirty else None),
        "change_90d_pct": pct_change(latest["supply_usd"], ninety["supply_usd"] if ninety else None),
        "change_30d_usd": latest["supply_usd"] - thirty["supply_usd"] if thirty else None,
        "change_90d_usd": latest["supply_usd"] - ninety["supply_usd"] if ninety else None,
    }


def extract_etf_flows(payload: dict[str, Any]) -> dict[str, Any]:
    """Return settled daily ETF flow and rolling 5/20/60-session sums."""
    if payload.get("code") not in (0, "0", None):
        raise DataUnavailable(f"SoSoValue API error: {payload.get('message', 'unknown error')}")
    data = payload.get("data")
    if isinstance(data, dict):
        data = data.get("list") or []
    if not isinstance(data, list):
        raise DataUnavailable("SoSoValue response did not contain a flow list")
    valid = []
    for row in data:
        try:
            value = row.get("total_net_inflow")
            if value is None:
                continue  # newest T+1 row can be null until flows settle
            valid.append({"date": str(row["date"]), "net_inflow_usd": float(value)})
        except (KeyError, TypeError, ValueError):
            continue
    valid.sort(key=lambda item: item["date"], reverse=True)
    if not valid:
        raise DataUnavailable("No settled ETF flow rows were returned")
    def window_sum(sessions: int) -> dict[str, Any]:
        selected = valid[:sessions]
        return {
            "net_flow_usd": sum(item["net_inflow_usd"] for item in selected),
            "sessions_included": len(selected),
        }

    return {
        "latest_date": valid[0]["date"],
        "latest_flow_usd": valid[0]["net_inflow_usd"],
        # Preserve the original five-session fields for backwards compatibility.
        "latest_five_sessions_usd": window_sum(5)["net_flow_usd"],
        "sessions_included": window_sum(5)["sessions_included"],
        "latest_20_sessions": window_sum(20),
        "latest_60_sessions": window_sum(60),
    }


class PublicCryptoDataProvider:
    """Public API adapter. The dashboard calculation layer is provider-agnostic."""

    def get_binance_ticker(self, symbol: str) -> dict[str, Any]:
        query = urlencode({"symbol": symbol})
        payload = http_json(f"{BINANCE_SPOT}/api/v3/ticker/24hr?{query}")
        if not isinstance(payload, dict) or "lastPrice" not in payload:
            raise DataUnavailable(f"Binance returned no ticker for {symbol}")
        return payload

    def get_binance_klines(self, symbol: str, futures: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        base = BINANCE_FUTURES if futures else BINANCE_SPOT
        path = "/fapi/v1/klines" if futures else "/api/v3/klines"
        query = urlencode({"symbol": symbol, "interval": "1d", "limit": limit})
        payload = http_json(f"{base}{path}?{query}")
        if not isinstance(payload, list):
            raise DataUnavailable(f"Binance returned invalid daily candles for {symbol}")
        candles = parse_binance_klines(payload)
        if not candles:
            raise DataUnavailable(f"Binance returned no completed daily candles for {symbol}")
        return candles

    def get_stablecoin_supply(self) -> dict[str, Any]:
        rows = http_json(f"{DEFILLAMA}/stablecoincharts/all")
        if not isinstance(rows, list):
            raise DataUnavailable("DefiLlama returned an invalid stablecoin history")
        return extract_stablecoin_supply(rows)

    def get_btc_dominance(self) -> dict[str, Any]:
        payload = http_json(f"{COINPAPRIKA}/global")
        value = payload.get("bitcoin_dominance_percentage") if isinstance(payload, dict) else None
        if value is None:
            raise DataUnavailable("CoinPaprika returned no BTC dominance value")
        return {
            "dominance_pct": float(value),
            "as_of": payload.get("last_updated"),
            "retrieved_at": utc_iso(),
        }

    def get_etf_flows(self, symbol: str, country_code: str, api_key: str) -> dict[str, Any]:
        query = urlencode({"symbol": symbol, "country_code": country_code, "limit": 90})
        payload = http_json(
            f"{SOSOVALUE}/etfs/summary-history?{query}",
            headers={"x-soso-api-key": api_key},
        )
        if not isinstance(payload, dict):
            raise DataUnavailable("SoSoValue returned an invalid ETF response")
        return extract_etf_flows(payload)


def build_snapshot(
    provider: Optional[PublicCryptoDataProvider] = None,
    soso_api_key: Optional[str] = None,
) -> dict[str, Any]:
    provider = provider or PublicCryptoDataProvider()
    snapshot: dict[str, Any] = {
        "retrieved_at_utc": utc_iso(),
        "assets": {},
        "stablecoins": None,
        "btc_dominance": None,
        "etf_flows": {},
        "source_errors": {},
    }

    for asset, details in ASSETS.items():
        symbol = details["symbol"]
        item: dict[str, Any] = {
            "symbol": symbol,
            "price_usd": None,
            "change_24h_pct": None,
            "price_as_of": None,
            "returns_pct": {"7d": None, "30d": None, "90d": None},
            "relative_strength_vs_btc_pct": {"7d": None, "30d": None, "90d": None},
            "spot_flow": {"1d": None, "7d": None},
            "perp_flow": {"1d": None, "7d": None},
            "errors": [],
        }
        try:
            quote = provider.get_binance_ticker(symbol)
            item["price_as_of"] = utc_iso(int(quote.get("closeTime", 0)) / 1000) if quote.get("closeTime") else None
            if not is_fresh(item["price_as_of"], max_age_seconds=900):
                raise DataUnavailable(f"{symbol} quote is stale or has no source timestamp")
            item["price_usd"] = float(quote["lastPrice"])
            item["change_24h_pct"] = float(quote["priceChangePercent"])
        except Exception as exc:  # each source/asset fails independently
            item["errors"].append(f"spot quote: {exc}")

        try:
            spot_candles = provider.get_binance_klines(symbol, futures=False, limit=100)
            closes = [row["close"] for row in spot_candles]
            item["returns_pct"] = {
                "7d": candle_return(closes, 7),
                "30d": candle_return(closes, 30),
                "90d": candle_return(closes, 90),
            }
            for days, key in ((1, "1d"), (7, "7d")):
                item["spot_flow"][key] = taker_imbalance(spot_candles, days)
            item["candles_as_of"] = utc_iso(spot_candles[-1]["close_time_ms"] / 1000)
        except Exception as exc:
            item["errors"].append(f"spot candles/flow: {exc}")

        try:
            perp_candles = provider.get_binance_klines(symbol, futures=True, limit=10)
            for days, key in ((1, "1d"), (7, "7d")):
                item["perp_flow"][key] = taker_imbalance(perp_candles, days)
            item["perp_candles_as_of"] = utc_iso(perp_candles[-1]["close_time_ms"] / 1000)
        except Exception as exc:
            item["errors"].append(f"perpetual flow: {exc}")

        snapshot["assets"][asset] = item

    # Persist ratio-based relative strength in the snapshot as well as rendering it.
    btc_returns = (snapshot["assets"].get("BTC") or {}).get("returns_pct") or {}
    for asset in ("ETH", "SOL"):
        asset_returns = (snapshot["assets"].get(asset) or {}).get("returns_pct") or {}
        snapshot["assets"][asset]["relative_strength_vs_btc_pct"] = {
            period: relative_return(asset_returns.get(period), btc_returns.get(period))
            for period in ("7d", "30d", "90d")
        }
    snapshot["assets"]["BTC"]["relative_strength_vs_btc_pct"] = {
        "7d": 0.0, "30d": 0.0, "90d": 0.0
    }

    try:
        snapshot["stablecoins"] = provider.get_stablecoin_supply()
    except Exception as exc:
        snapshot["source_errors"]["stablecoins"] = str(exc)

    try:
        snapshot["btc_dominance"] = provider.get_btc_dominance()
    except Exception as exc:
        snapshot["source_errors"]["btc_dominance"] = str(exc)

    if not soso_api_key:
        snapshot["source_errors"]["etf_flows"] = "Not configured: set SOSO_API_KEY to enable SoSoValue ETF flows."
    else:
        for asset, country_code in ETF_MARKETS.items():
            try:
                snapshot["etf_flows"][asset] = {
                    "country_code": country_code,
                    **provider.get_etf_flows(asset, country_code, soso_api_key),
                }
            except Exception as exc:
                snapshot["etf_flows"][asset] = {
                    "country_code": country_code,
                    "error": str(exc),
                }
    return snapshot


class CryptoSnapshotStore:
    """Optional additive store in the existing articles.db; migration is explicit."""

    TABLE = "crypto_dashboard_daily"

    def __init__(self, db_path: Path = DB_FILE):
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def migrate(self) -> None:
        with closing(self._connect()) as db:
            with db:
                db.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE} (
                    snapshot_date_utc TEXT PRIMARY KEY,
                    captured_at_utc TEXT NOT NULL,
                    btc_dominance_pct REAL,
                    stablecoin_supply_usd REAL,
                    snapshot_json TEXT NOT NULL
                )
            """)

    def is_migrated(self) -> bool:
        if not self.db_path.exists():
            return False
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (self.TABLE,),
            ).fetchone()
            return row is not None

    def save(self, snapshot: dict[str, Any]) -> bool:
        if not self.is_migrated():
            return False
        captured = parse_iso_utc(snapshot["retrieved_at_utc"])
        date_key = captured.date().isoformat()
        dominance = (snapshot.get("btc_dominance") or {}).get("dominance_pct")
        stable = (snapshot.get("stablecoins") or {}).get("supply_usd")
        with closing(self._connect()) as db:
            with db:
                db.execute(f"""
                INSERT INTO {self.TABLE}
                    (snapshot_date_utc, captured_at_utc, btc_dominance_pct,
                     stablecoin_supply_usd, snapshot_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(snapshot_date_utc) DO UPDATE SET
                    captured_at_utc=excluded.captured_at_utc,
                    btc_dominance_pct=excluded.btc_dominance_pct,
                    stablecoin_supply_usd=excluded.stablecoin_supply_usd,
                    snapshot_json=excluded.snapshot_json
            """, (
                date_key,
                snapshot["retrieved_at_utc"],
                dominance,
                stable,
                json.dumps(snapshot, separators=(",", ":")),
            ))

    def history(self, days: int = 31) -> list[dict[str, Any]]:
        if not self.is_migrated():
            return []
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
        with closing(self._connect()) as db:
            rows = db.execute(
                f"SELECT snapshot_date_utc, captured_at_utc, btc_dominance_pct, "
                f"stablecoin_supply_usd FROM {self.TABLE} "
                "WHERE snapshot_date_utc >= ? ORDER BY snapshot_date_utc ASC",
                (cutoff,),
            ).fetchall()
        return [dict(row) for row in rows]


def historical_delta(history: list[dict[str, Any]], field: str, current: Optional[float], days: int) -> Optional[dict[str, Any]]:
    if current is None or not history:
        return None
    today = datetime.now(timezone.utc).date()
    target = today - timedelta(days=days)
    candidates = [row for row in history if row.get(field) is not None and row["snapshot_date_utc"] <= target.isoformat()]
    if not candidates:
        return None
    prior = candidates[-1]
    prior_value = float(prior[field])
    if prior_value == 0:
        return None
    return {
        "absolute_change": float(current) - prior_value,
        "prior_date": prior["snapshot_date_utc"],
        "prior_value": prior_value,
    }


def money(value: Optional[float], compact: bool = True) -> str:
    if value is None:
        return "n/a"
    sign = "-" if value < 0 else ""
    amount = abs(value)
    if compact:
        for threshold, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
            if amount >= threshold:
                return f"{sign}${amount / threshold:,.2f}{suffix}"
    return f"{sign}${amount:,.2f}"


def percent(value: Optional[float], signed: bool = True) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.2f}%" if signed else f"{value:.2f}%"


def flow_label(flow: Optional[dict[str, Any]]) -> str:
    if not flow or flow.get("imbalance_pct") is None:
        return "n/a"
    return f"{flow['imbalance_pct']:+.1f}% ({money(flow.get('net_quote'))})"


def render_dashboard(snapshot: dict[str, Any], history: Optional[list[dict[str, Any]]] = None, store_migrated: bool = False) -> str:
    history = history or []
    regime_score = calculate_liquidity_regime(snapshot, history)
    lines = [
        "CRYPTO LIQUIDITY & RELATIVE STRENGTH",
        f"Retrieved: {snapshot.get('retrieved_at_utc', 'unknown')}",
        "Prices: Binance spot BTC/ETH/SOL-USDT; daily returns use completed UTC candles.",
        "",
        "ASSET / PRICE / 24H / 7D / 30D / 90D / RELATIVE TO BTC (7D / 30D / 90D)",
    ]
    btc_returns = snapshot.get("assets", {}).get("BTC", {}).get("returns_pct") or {}
    for asset in ("BTC", "ETH", "SOL"):
        item = snapshot.get("assets", {}).get(asset, {})
        returns = item.get("returns_pct") or {}
        relative_strength = item.get("relative_strength_vs_btc_pct") or {}
        if asset != "BTC":
            relative_strength = {
                period: relative_return(returns.get(period), btc_returns.get(period))
                for period in ("7d", "30d", "90d")
            }
        else:
            relative_strength = {"7d": 0.0, "30d": 0.0, "90d": 0.0}
        price = item.get("price_usd")
        price_text = f"${price:,.2f}" if price is not None else "n/a"
        lines.append(
            f"{asset}: {price_text} | {percent(item.get('change_24h_pct'))} | "
            f"{percent(returns.get('7d'))} | {percent(returns.get('30d'))} | "
            f"{percent(returns.get('90d'))} | "
            f"{percent(relative_strength.get('7d'))} / {percent(relative_strength.get('30d'))} / "
            f"{percent(relative_strength.get('90d'))}"
        )
        spot = item.get("spot_flow") or {}
        perp = item.get("perp_flow") or {}
        lines.append(
            f"  Binance taker imbalance (1D / 7D): spot {flow_label(spot.get('1d'))} / "
            f"{flow_label(spot.get('7d'))}; USD-M perp {flow_label(perp.get('1d'))} / {flow_label(perp.get('7d'))}"
        )
        lines.append(
            f"  Source timestamps: quote {item.get('price_as_of') or 'n/a'}; "
            f"spot candles {item.get('candles_as_of') or 'n/a'}; "
            f"perp candles {item.get('perp_candles_as_of') or 'n/a'}"
        )
        for error in item.get("errors", []):
            lines.append(f"  Data warning: {error}")

    lines.extend(["", "LIQUIDITY REGIME SCORE"])
    sv = regime_score.get("score_0_100")
    score_text = format(sv, ".1f") + "/100" if sv is not None else "n/a"
    lines.append(regime_score["regime"] + " | Score " + score_text + " | Coverage " + format(regime_score["coverage_pct"], ".0f") + "%")
    lines.append("DCA posture: " + regime_score["dca_posture"])
    for name, component in regime_score["components"].items():
        value = component.get("score")
        component_text = format(value, "+.2f") if value is not None else "n/a"
        lines.append("  " + name.replace("_", " ") + " (" + str(component["weight"]) + "%): " + component_text + "; " + component["detail"])
    lines.extend(["", "LIQUIDITY & MARKET BREADTH"])
    dominance = snapshot.get("btc_dominance") or {}
    dominance_value = dominance.get("dominance_pct")
    dom_7d = historical_delta(history, "btc_dominance_pct", dominance_value, 7)
    dom_30d = historical_delta(history, "btc_dominance_pct", dominance_value, 30)
    dom_text = percent(dominance_value, signed=False) if dominance_value is not None else "n/a"
    if dom_7d:
        dom_text += f" ({dom_7d['absolute_change']:+.2f}pp / 7D)"
    elif dominance_value is not None:
        dom_text += " (history building)"
    if dom_30d:
        dom_text += f" ({dom_30d['absolute_change']:+.2f}pp / 30D)"
    dominance_stamp = dominance.get("as_of") or f"retrieved {dominance.get('retrieved_at', 'n/a')} (source timestamp unavailable)"
    lines.append(f"BTC dominance: {dom_text} | {dominance_stamp}")

    stable = snapshot.get("stablecoins") or {}
    if stable.get("supply_usd") is not None:
        lines.append(
            f"USD-pegged stablecoin supply: {money(stable['supply_usd'])} | "
            f"7D {percent(stable.get('change_7d_pct'))} | 30D {percent(stable.get('change_30d_pct'))} | "
            f"90D {percent(stable.get('change_90d_pct'))} | "
            f"30D Δ {money(stable.get('change_30d_usd'))} | 90D Δ {money(stable.get('change_90d_usd'))} | "
            f"as of {stable.get('as_of', 'n/a')}"
        )
    else:
        lines.append(f"USD-pegged stablecoin supply: unavailable ({snapshot.get('source_errors', {}).get('stablecoins', 'no data')})")

    lines.append("ETF net flows (SoSoValue; settled sessions, USD; rolling 4W≈20 and 12W≈60 trading sessions):")
    if snapshot.get("etf_flows"):
        for asset in ("BTC", "ETH", "SOL"):
            flow = snapshot["etf_flows"].get(asset)
            if not flow:
                lines.append(f"  {asset}: n/a")
            elif flow.get("error"):
                lines.append(f"  {asset} ({flow.get('country_code')}): unavailable ({flow['error']})")
            else:
                lines.append(
                    f"  {asset} ({flow.get('country_code')}): latest {flow.get('latest_date')} "
                    f"{money(flow.get('latest_flow_usd'))}; 5S {money(flow.get('latest_five_sessions_usd'))}; "
                    f"4W {money((flow.get('latest_20_sessions') or {}).get('net_flow_usd'))} "
                    f"({(flow.get('latest_20_sessions') or {}).get('sessions_included', 0)} sessions); "
                    f"12W {money((flow.get('latest_60_sessions') or {}).get('net_flow_usd'))} "
                    f"({(flow.get('latest_60_sessions') or {}).get('sessions_included', 0)} sessions)"
                )
    else:
        lines.append(f"  unavailable ({snapshot.get('source_errors', {}).get('etf_flows', 'no data')})")

    dom_error = snapshot.get("source_errors", {}).get("btc_dominance")
    if dom_error:
        lines.append(f"BTC dominance source warning: {dom_error}")
    storage_error = snapshot.get("source_errors", {}).get("snapshot_storage")
    if storage_error:
        lines.append(f"Snapshot storage warning: {storage_error}")
    stable_error = snapshot.get("source_errors", {}).get("stablecoins")
    if stable_error and stable.get("supply_usd") is None:
        lines.append(f"Stablecoin source warning: {stable_error}")
    if not store_migrated:
        lines.append("Trend history: not saved yet. Back up data/articles.db, then run: python -m src.crypto_dashboard --migrate")
    elif dominance_value is not None:
        lines.append("Trend history: daily snapshots saved in the existing data/articles.db")

    lines.extend([
        "",
        "Interpretation notes:",
        "- Relative strength = return of the asset/BTC price ratio over 7D/30D/90D; positive means outperforming BTC.",
        "- Taker imbalance is Binance-only spot/perpetual flow proxy, not total-market flow.",
        "- Stablecoin supply is USD-pegged circulating supply with 7D/30D/90D changes; ETF flows are T+1 and market-specific (BTC/ETH US, SOL HK). 4W/12W ETF windows use 20/60 settled trading sessions, not calendar days.",
        "- Liquidity regime score: stablecoins 25%, US BTC/ETH ETF flows 25%, inverse BTC dominance 20%, ETH/SOL BTC-relative strength 30%; directional heuristic, not a predictive model or trading signal.",
        "- Available component weights are renormalized; no regime is issued below 60% coverage. SOL HK ETF flows are excluded. Missing data is never treated as zero.",
        "- Missing/stale data is shown as n/a; this dashboard does not generate trades or orders.",
    ])
    return "\n".join(lines)


def run_dashboard(db_path: Path = DB_FILE, soso_api_key: Optional[str] = None) -> str:
    snapshot = build_snapshot(soso_api_key=soso_api_key or os.getenv("SOSO_API_KEY"))
    store = CryptoSnapshotStore(db_path)
    try:
        migrated = store.is_migrated()
        if migrated:
            store.save(snapshot)
        history = store.history() if migrated else []
    except Exception as exc:
        LOGGER.exception("Could not persist crypto dashboard snapshot")
        snapshot.setdefault("source_errors", {})["snapshot_storage"] = str(exc)
        migrated = False
        history = []
    rendered = render_dashboard(snapshot, history, store_migrated=migrated)
    try:
        from src.seller_exhaustion import build_seller_exhaustion_monitor, render_seller_exhaustion_monitor
        seller_monitor = build_seller_exhaustion_monitor(
            PublicCryptoDataProvider(),
            snapshot.get("etf_flows"),
        )
        rendered += render_seller_exhaustion_monitor(seller_monitor)
    except Exception as exc:
        LOGGER.exception("Bitcoin seller-exhaustion monitor failed")
        rendered += "\\n\\nBITCOIN SELLER-EXHAUSTION MONITOR\\nUnavailable: " + str(exc)
    return rendered


def main() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    parser = argparse.ArgumentParser(description="Crypto liquidity and relative-strength dashboard")
    parser.add_argument("--migrate", action="store_true", help="add the crypto snapshot table to existing data/articles.db")
    parser.add_argument("--once", action="store_true", help="fetch and print one dashboard snapshot")
    parser.add_argument("--db", type=Path, default=DB_FILE, help="SQLite database path (defaults to data/articles.db)")
    args = parser.parse_args()

    if args.migrate:
        CryptoSnapshotStore(args.db).migrate()
        print(f"Migration complete: {args.db} ({CryptoSnapshotStore.TABLE})")
    if args.once:
        print(run_dashboard(args.db))
    if not args.migrate and not args.once:
        parser.error("choose --migrate and/or --once")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
