"""BTC seller-exhaustion diagnostics for the existing crypto dashboard.

Metrics are descriptive market-structure observations, not a bottom detector or
trading signal. Binance spot/perpetual data are exchange-specific proxies.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _pct(current: float | None, previous: float | None) -> float | None:
    if current is None or previous in (None, 0):
        return None
    return (current / previous - 1.0) * 100.0


def _period_metrics(candles: list[dict[str, Any]]) -> dict[str, float | None]:
    if not candles:
        return {"sell_quote_usd": None, "downside_pct": None, "impact_pct_per_1bn": None}
    sell_quote = 0.0
    downside = 0.0
    valid = 0
    for index, candle in enumerate(candles):
        total = float(candle.get("quote_volume") or 0)
        buy = float(candle.get("taker_buy_quote") or 0)
        sell_quote += max(total - buy, 0.0)
        if index:
            previous = float(candles[index - 1].get("close") or 0)
            close = float(candle.get("close") or 0)
            if previous > 0 and close > 0:
                change = (close / previous - 1.0) * 100.0
                downside += max(-change, 0.0)
                valid += 1
    impact = downside / (sell_quote / 1_000_000_000) if sell_quote > 0 and valid else None
    return {"sell_quote_usd": sell_quote, "downside_pct": downside, "impact_pct_per_1bn": impact}


def _money(value: float | None) -> str:
    if value is None:
        return "n/a"
    sign = "-" if value < 0 else ""
    amount = abs(value)
    if amount >= 1e9:
        return f"{sign}${amount / 1e9:.2f}B"
    if amount >= 1e6:
        return f"{sign}${amount / 1e6:.1f}M"
    return f"{sign}${amount:,.0f}"


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.2f}%"


def _fetch_derivatives_context() -> dict[str, Any]:
    # Import lazily to avoid a module-level dependency cycle.
    from src.crypto_dashboard import BINANCE_FUTURES, http_json
    result: dict[str, Any] = {"open_interest_change_24h_pct": None, "funding_rate": None, "as_of_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    try:
        from urllib.parse import urlencode
        query = urlencode({"symbol": "BTCUSDT", "period": "1d", "limit": 2})
        rows = http_json(f"{BINANCE_FUTURES}/futures/data/openInterestHist?{query}")
        if isinstance(rows, list) and len(rows) >= 2:
            old = float(rows[-2].get("sumOpenInterestValue") or 0)
            new = float(rows[-1].get("sumOpenInterestValue") or 0)
            result["open_interest_change_24h_pct"] = _pct(new, old)
            result["open_interest_as_of"] = datetime.fromtimestamp(int(rows[-1]["timestamp"]) / 1000, timezone.utc).isoformat()
        else:
            result["open_interest_error"] = "Binance returned fewer than two daily open-interest observations"
    except Exception as exc:
        result["open_interest_error"] = str(exc)
    try:
        rows = http_json(f"{BINANCE_FUTURES}/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1")
        if isinstance(rows, list) and rows:
            result["funding_rate"] = float(rows[-1]["fundingRate"]) * 100.0
            result["funding_as_of"] = datetime.fromtimestamp(int(rows[-1]["fundingTime"]) / 1000, timezone.utc).isoformat()
        else:
            result["funding_error"] = "Binance returned no funding observation"
    except Exception as exc:
        result["funding_error"] = str(exc)
    return result


def build_seller_exhaustion_monitor(provider: Any, etf_flows: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build five transparent BTC seller-exhaustion observations."""
    result: dict[str, Any] = {"retrieved_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), "errors": {}}
    try:
        spot = provider.get_binance_klines("BTCUSDT", futures=False, limit=30)
        if len(spot) < 11:
            raise ValueError(f"Only {len(spot)} completed spot candles; 11 required")
        recent = _period_metrics(spot[-3:])
        prior = _period_metrics(spot[-10:-3])
        recent_daily = recent["sell_quote_usd"] / 3 if recent["sell_quote_usd"] is not None else None
        prior_daily = prior["sell_quote_usd"] / 7 if prior["sell_quote_usd"] is not None else None
        recent_impact = recent["impact_pct_per_1bn"]
        prior_impact = prior["impact_pct_per_1bn"]
        result["spot_selling"] = {
            "recent_3d_sell_quote_usd": recent["sell_quote_usd"],
            "prior_7d_avg_daily_sell_quote_usd": prior_daily,
            "recent_3d_avg_daily_sell_quote_usd": recent_daily,
            "avg_daily_sell_volume_change_pct": _pct(recent_daily, prior_daily),
            "recent_3d_downside_pct": recent["downside_pct"],
            "prior_7d_downside_pct": prior["downside_pct"],
            "recent_3d_downside_impact_pct_per_1bn": recent_impact,
            "prior_7d_downside_impact_pct_per_1bn": prior_impact,
            "impact_change_pct": _pct(recent_impact, prior_impact),
            "candles_as_of_utc": datetime.fromtimestamp(spot[-1]["close_time_ms"] / 1000, timezone.utc).isoformat(),
        }
    except Exception as exc:
        result["errors"]["spot_selling"] = str(exc)

    try:
        spot_candles = provider.get_binance_klines("BTCUSDT", futures=False, limit=10)
        perp_candles = provider.get_binance_klines("BTCUSDT", futures=True, limit=10)
        from src.crypto_dashboard import taker_imbalance
        result["spot_vs_perpetual"] = {
            "spot_1d": taker_imbalance(spot_candles, 1),
            "spot_7d": taker_imbalance(spot_candles, 7),
            "perpetual_1d": taker_imbalance(perp_candles, 1),
            "perpetual_7d": taker_imbalance(perp_candles, 7),
            "spot_candles_as_of_utc": datetime.fromtimestamp(spot_candles[-1]["close_time_ms"] / 1000, timezone.utc).isoformat(),
            "perpetual_candles_as_of_utc": datetime.fromtimestamp(perp_candles[-1]["close_time_ms"] / 1000, timezone.utc).isoformat(),
        }
    except Exception as exc:
        result["errors"]["spot_vs_perpetual"] = str(exc)

    result["derivatives_context"] = _fetch_derivatives_context()

    flows = etf_flows or {}
    btc_flow = flows.get("BTC") or {}
    result["us_spot_etf_flows"] = {
        "latest_date": btc_flow.get("latest_date"),
        "latest_flow_usd": btc_flow.get("latest_flow_usd"),
        "latest_5_sessions_usd": btc_flow.get("latest_five_sessions_usd"),
        "latest_20_sessions": btc_flow.get("latest_20_sessions"),
        "error": btc_flow.get("error") or ("Not configured" if not btc_flow else None),
        "market": "US spot BTC ETFs",
    }
    return result


def render_seller_exhaustion_monitor(monitor: dict[str, Any]) -> str:
    lines = [
        "",
        "BITCOIN SELLER-EXHAUSTION MONITOR",
        f"Retrieved: {monitor.get('retrieved_at_utc', 'n/a')}",
        "Descriptive diagnostics only; not a bottom detector or trading signal.",
        "",
        "1) SPOT SELLING VOLUME (Binance BTCUSDT)",
    ]
    selling = monitor.get("spot_selling") or {}
    if selling:
        lines.extend([
            f"  3D average daily aggressive-sell quote volume: {_money(selling.get('recent_3d_avg_daily_sell_quote_usd'))}",
            f"  Previous 7D average daily sell volume: {_money(selling.get('prior_7d_avg_daily_sell_quote_usd'))}",
            f"  Change in daily sell volume: {_percent(selling.get('avg_daily_sell_volume_change_pct'))}",
            f"  Spot candle as of: {selling.get('candles_as_of_utc', 'n/a')}",
        ])
    else:
        lines.append(f"  unavailable ({monitor.get('errors', {}).get('spot_selling', 'no data')})")

    lines.extend(["", "2) PRICE IMPACT OF SELLING"])
    if selling:
        lines.extend([
            f"  Downside move per $1B aggressive-sell volume, recent 3D: {selling.get('recent_3d_downside_impact_pct_per_1bn') if selling.get('recent_3d_downside_impact_pct_per_1bn') is not None else 'n/a'}%",
            f"  Previous 7D comparison: {selling.get('prior_7d_downside_impact_pct_per_1bn') if selling.get('prior_7d_downside_impact_pct_per_1bn') is not None else 'n/a'}%",
            f"  Change in downside impact: {_percent(selling.get('impact_change_pct'))}",
        ])
    else:
        lines.append("  unavailable; spot-selling data missing")

    lines.extend(["", "3) SPOT BUYING VS PERPETUALS"])
    flow = monitor.get("spot_vs_perpetual") or {}
    if flow:
        for period in ("1d", "7d"):
            s = (flow.get("spot_" + period) or {}).get("imbalance_pct")
            p = (flow.get("perpetual_" + period) or {}).get("imbalance_pct")
            lines.append(f"  {period.upper()} taker imbalance: spot {_percent(s)}; USD-M perpetual {_percent(p)}")
        lines.append(f"  Candle timestamps (UTC): spot {flow.get('spot_candles_as_of_utc', 'n/a')}; perpetual {flow.get('perpetual_candles_as_of_utc', 'n/a')}")
    else:
        lines.append(f"  unavailable ({monitor.get('errors', {}).get('spot_vs_perpetual', 'no data')})")

    lines.extend(["", "4) OPEN INTEREST & FUNDING (Binance USD-M BTCUSDT)"])
    derivatives = monitor.get("derivatives_context") or {}
    oi = derivatives.get("open_interest_change_24h_pct")
    funding = derivatives.get("funding_rate")
    lines.append(f"  Open-interest notional change, 24H: {_percent(oi)}")
    lines.append(f"  Latest funding rate: {_percent(funding)} (per funding interval; not annualized)")
    if derivatives.get("open_interest_error"):
        lines.append(f"  Open-interest warning: {derivatives['open_interest_error']}")
    if derivatives.get("funding_error"):
        lines.append(f"  Funding warning: {derivatives['funding_error']}")
    lines.append(f"  Derivatives data retrieved: {derivatives.get('as_of_utc', 'n/a')}")

    lines.extend(["", "5) US SPOT BTC ETF FLOWS"])
    etf = monitor.get("us_spot_etf_flows") or {}
    lines.append(f"  Latest settled session ({etf.get('latest_date') or 'n/a'}): {_money(etf.get('latest_flow_usd'))}")
    lines.append(f"  Latest 5 settled sessions: {_money(etf.get('latest_5_sessions_usd'))}")
    twenty = etf.get("latest_20_sessions") or {}
    lines.append(f"  Latest 20 settled sessions: {_money(twenty.get('net_flow_usd'))} ({twenty.get('sessions_included', 0)} sessions)")
    if etf.get("error"):
        lines.append(f"  ETF flow warning: {etf['error']}")
    lines.extend([
        "",
        "READING THE SIGNAL",
        "- More exhaustion-consistent: sell volume and downside impact both decline; spot imbalance improves; ETF flows turn supportive.",
        "- Caution: falling sell volume alone can mean low participation, while rising open interest/funding can reflect crowded leverage.",
        "- No composite score is issued: these measures have different units, coverage and update schedules. Missing data is not zero.",
        "- Binance order flow is venue-specific; ETF flows are settled T+1 and may lag. Compare timestamps before drawing conclusions.",
    ])
    return "\n".join(lines)
