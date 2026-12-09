import unittest
from datetime import datetime, timedelta, timezone
from src.crypto_indicators import Observation, flow_signal, stablecoin_supply_signal, relative_strength_signal, buyback_signal

class CryptoIndicatorTests(unittest.TestCase):
    def setUp(self): self.now=datetime(2026,12,9,12,tzinfo=timezone.utc)
    def row(self, metric, value, when, asset=None): return Observation(metric,value,when,'test','USD',asset)
    def test_etf_flows_sum(self):
        rows=[self.row('etf_net_flow_usd',100,self.now-timedelta(days=1),'BTC'),self.row('etf_net_flow_usd',-25,self.now-timedelta(days=2),'BTC')]
        signal=flow_signal(rows,'BTC',now=self.now)
        self.assertEqual(signal.value,75); self.assertEqual(signal.status,'positive')
    def test_missing_flow_is_unknown_not_zero(self):
        signal=flow_signal([],'BTC',now=self.now)
        self.assertIsNone(signal.value); self.assertEqual(signal.status,'unknown')
    def test_stablecoin_supply_growth(self):
        rows=[self.row('stablecoin_supply_usd',1000,self.now-timedelta(days=8)),self.row('stablecoin_supply_usd',1020,self.now)]
        signal=stablecoin_supply_signal(rows,now=self.now)
        self.assertAlmostEqual(signal.value,2.0); self.assertEqual(signal.status,'positive')
    def test_relative_strength(self):
        rows=[]
        for asset,old,new in [('BTC',100,110),('ETH',50,60)]:
            rows += [self.row('spot_price_usd',old,self.now-timedelta(days=31),asset),self.row('spot_price_usd',new,self.now,asset)]
        signal=relative_strength_signal(rows,'ETH',days=30,now=self.now)
        self.assertAlmostEqual(signal.value,10.0); self.assertEqual(signal.status,'outperforming')
    def test_buyback_requires_verified_observation(self):
        signal=buyback_signal([],'HYPE',now=self.now)
        self.assertIsNone(signal.value); self.assertEqual(signal.status,'unknown')
        signal=buyback_signal([self.row('buyback_usd',250000,self.now,'HYPE')],'HYPE',now=self.now)
        self.assertEqual(signal.value,250000)

if __name__ == '__main__': unittest.main()
