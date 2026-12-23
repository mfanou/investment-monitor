import unittest
from unittest.mock import patch

from src.seller_exhaustion import _period_metrics, build_seller_exhaustion_monitor


class SellerExhaustionTests(unittest.TestCase):
    def test_period_metrics_estimates_aggressive_sell_volume_and_downside_impact(self):
        candles = [
            {"close": 100.0, "quote_volume": 1000.0, "taker_buy_quote": 400.0},
            {"close": 95.0, "quote_volume": 2000.0, "taker_buy_quote": 800.0},
            {"close": 97.0, "quote_volume": 1000.0, "taker_buy_quote": 600.0},
        ]
        result = _period_metrics(candles)
        self.assertAlmostEqual(result["sell_quote_usd"], 2200.0)
        self.assertAlmostEqual(result["downside_pct"], 5.0)
        self.assertAlmostEqual(result["impact_pct_per_1bn"], 5.0 / (2200.0 / 1_000_000_000))

    def test_monitor_keeps_missing_etf_flows_missing(self):
        class Provider:
            def get_binance_klines(self, symbol, futures=False, limit=30):
                rows = []
                for i in range(30):
                    rows.append({
                        "close": 100.0 + i,
                        "quote_volume": 1_000_000.0,
                        "taker_buy_quote": 550_000.0,
                        "close_time_ms": 1_800_000_000_000 + i * 86_400_000,
                    })
                return rows

        with patch("src.seller_exhaustion._fetch_derivatives_context", return_value={}):
            result = build_seller_exhaustion_monitor(Provider(), {})
        self.assertIsNone(result["us_spot_etf_flows"]["latest_flow_usd"])
        self.assertEqual(result["us_spot_etf_flows"]["error"], "Not configured")
        self.assertIn("spot_selling", result)
        self.assertIn("spot_vs_perpetual", result)


if __name__ == "__main__":
    unittest.main()
