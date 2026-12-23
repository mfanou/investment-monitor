import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.crypto_dashboard import (
    CryptoSnapshotStore,
    candle_return,
    extract_etf_flows,
    extract_stablecoin_supply,
    historical_delta,
    parse_binance_klines,
    pct_change,
    relative_return,
    taker_imbalance,
)


class CryptoDashboardCalculationTests(unittest.TestCase):
    def test_pct_change_handles_missing_and_zero_baseline(self):
        self.assertAlmostEqual(pct_change(110, 100), 10)
        self.assertIsNone(pct_change(110, None))
        self.assertIsNone(pct_change(110, 0))

    def test_relative_return_uses_asset_to_btc_ratio(self):
        self.assertAlmostEqual(relative_return(10.0, 5.0), ((1.10 / 1.05) - 1.0) * 100.0)
        self.assertIsNone(relative_return(None, 5.0))

    def test_candle_return_uses_completed_bar_window(self):
        self.assertAlmostEqual(candle_return([100, 101, 102, 110], 3), 10)
        self.assertIsNone(candle_return([100, 101], 3))

    def test_taker_imbalance(self):
        candles = [
            {"quote_volume": 100.0, "taker_buy_quote": 60.0},
            {"quote_volume": 200.0, "taker_buy_quote": 80.0},
        ]
        result = taker_imbalance(candles, 2)
        self.assertAlmostEqual(result["net_quote"], -20.0)
        self.assertAlmostEqual(result["imbalance_pct"], -20.0 / 300.0 * 100.0)

    def test_parse_binance_klines_excludes_incomplete_candle(self):
        now_ms = 2_000
        rows = [
            [0, "1", "1", "1", "10", "1", 999, "10", 1, "0.6", "6", "0"],
            [1000, "1", "1", "1", "20", "1", 2500, "20", 1, "0.6", "12", "0"],
        ]
        parsed = parse_binance_klines(rows, now_ms=now_ms)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["close"], 10.0)

    def test_stablecoin_supply_and_changes(self):
        base = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
        rows = [
            {"date": base, "totalCirculating": {"peggedUSD": 100.0}},
            {"date": base + 7 * 86400, "totalCirculating": {"peggedUSD": 105.0}},
            {"date": base + 30 * 86400, "totalCirculating": {"peggedUSD": 110.0}},
            {"date": base + 60 * 86400, "totalCirculating": {"peggedUSD": 115.0}},
            {"date": base + 90 * 86400, "totalCirculating": {"peggedUSD": 120.0}},
        ]
        result = extract_stablecoin_supply(rows)
        self.assertEqual(result["supply_usd"], 120.0)
        self.assertAlmostEqual(result["change_30d_pct"], (120 / 110 - 1) * 100)
        self.assertAlmostEqual(result["change_90d_pct"], 20.0)
        self.assertAlmostEqual(result["change_30d_usd"], 10.0)
        self.assertAlmostEqual(result["change_90d_usd"], 20.0)
        self.assertIsNone(result["change_7d_pct"])

    def test_etf_flows_skip_unsettled_null_rows(self):
        result = extract_etf_flows({"code": 0, "data": [
            {"date": "2026-12-14", "total_net_inflow": None},
            {"date": "2026-12-11", "total_net_inflow": 100.0},
            {"date": "2026-12-10", "total_net_inflow": -25.0},
        ]})
        self.assertEqual(result["latest_date"], "2026-12-11")
        self.assertEqual(result["latest_five_sessions_usd"], 75.0)
        self.assertEqual(result["sessions_included"], 2)
        self.assertEqual(result["latest_20_sessions"]["net_flow_usd"], 75.0)
        self.assertEqual(result["latest_20_sessions"]["sessions_included"], 2)
        self.assertEqual(result["latest_60_sessions"]["sessions_included"], 2)

    def test_etf_flow_rolling_windows_sum_latest_settled_sessions(self):
        rows = [
            {
                "date": (datetime(2026, 1, 1) + timedelta(days=i)).strftime("%Y-%m-%d"),
                "total_net_inflow": float(i),
            }
            for i in range(65)
        ]
        result = extract_etf_flows({"code": 0, "data": rows})
        self.assertEqual(result["latest_20_sessions"]["sessions_included"], 20)
        self.assertEqual(result["latest_20_sessions"]["net_flow_usd"], 1090.0)
        self.assertEqual(result["latest_60_sessions"]["sessions_included"], 60)
        self.assertEqual(result["latest_60_sessions"]["net_flow_usd"], 2070.0)



    def test_liquidity_regime_expansion_and_contraction(self):
        from src.crypto_dashboard import calculate_liquidity_regime
        today=datetime.now(timezone.utc).date()
        history=[
            {"snapshot_date_utc":(today-timedelta(days=30)).isoformat(),"btc_dominance_pct":55.0},
            {"snapshot_date_utc":(today-timedelta(days=7)).isoformat(),"btc_dominance_pct":54.0},
        ]
        snapshot={
            "stablecoins":{"change_30d_pct":2.0,"change_90d_pct":3.0},
            "etf_flows":{"BTC":{"latest_20_sessions":{"net_flow_usd":100},"latest_60_sessions":{"net_flow_usd":200}},
                         "ETH":{"latest_20_sessions":{"net_flow_usd":50},"latest_60_sessions":{"net_flow_usd":100}},
                         "SOL":{"latest_20_sessions":{"net_flow_usd":-999},"latest_60_sessions":{"net_flow_usd":-999}}},
            "btc_dominance":{"dominance_pct":53.0},
            "assets":{"ETH":{"relative_strength_vs_btc_pct":{"30d":4.0,"90d":5.0}},
                      "SOL":{"relative_strength_vs_btc_pct":{"30d":3.0,"90d":4.0}}},
        }
        result=calculate_liquidity_regime(snapshot,history)
        self.assertEqual(result["regime"],"LIQUIDITY EXPANSION")
        self.assertEqual(result["score_0_100"],100.0)
        self.assertEqual(result["coverage_pct"],100.0)
        snapshot["stablecoins"]={"change_30d_pct":-2.0,"change_90d_pct":-3.0}
        for asset in ("BTC","ETH"):
            for key in ("latest_20_sessions","latest_60_sessions"):
                snapshot["etf_flows"][asset][key]["net_flow_usd"] *= -1
        snapshot["assets"]["ETH"]["relative_strength_vs_btc_pct"]={"30d":-4.0,"90d":-5.0}
        snapshot["assets"]["SOL"]["relative_strength_vs_btc_pct"]={"30d":-3.0,"90d":-4.0}
        result=calculate_liquidity_regime(snapshot,history)
        self.assertEqual(result["regime"],"LIQUIDITY CONTRACTION")
        self.assertEqual(result["score_0_100"],0.0)

    def test_liquidity_regime_requires_minimum_data_coverage(self):
        from src.crypto_dashboard import calculate_liquidity_regime
        result=calculate_liquidity_regime({"stablecoins":{"change_30d_pct":1.0},"etf_flows":{},"assets":{},"btc_dominance":{}},[])
        self.assertEqual(result["regime"],"INSUFFICIENT DATA")
        self.assertEqual(result["coverage_pct"],25.0)
        self.assertIsNone(result["score_0_100"])


class CryptoDashboardStoreTests(unittest.TestCase):
    def test_explicit_migration_save_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "articles.db"
            store = CryptoSnapshotStore(path)
            self.assertFalse(store.is_migrated())
            store.migrate()
            self.assertTrue(store.is_migrated())
            # Migration is repeatable and leaves the existing news tables untouched.
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE IF NOT EXISTS articles (article_id TEXT PRIMARY KEY)")
            store.migrate()
            with sqlite3.connect(path) as db:
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn("articles", tables)
            self.assertIn("crypto_dashboard_daily", tables)
            snapshot = {
                "retrieved_at_utc": "2026-12-14T12:00:00Z",
                "btc_dominance": {"dominance_pct": 55.0},
                "stablecoins": {"supply_usd": 1000.0},
                "assets": {}, "etf_flows": {}, "source_errors": {},
            }
            self.assertTrue(store.save(snapshot))
            history = store.history()
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["btc_dominance_pct"], 55.0)

    def test_historical_delta_uses_prior_snapshot(self):
        prior_date = (datetime.now(timezone.utc).date() - timedelta(days=7)).isoformat()
        history = [{"snapshot_date_utc": prior_date, "btc_dominance_pct": 54.0}]
        result = historical_delta(history, "btc_dominance_pct", 55.0, 7)
        self.assertEqual(result["absolute_change"], 1.0)
        self.assertEqual(result["prior_date"], prior_date)


if __name__ == "__main__":
    unittest.main()
