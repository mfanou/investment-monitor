from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence

@dataclass(frozen=True)
class Observation:
    metric: str
    value: float
    observed_at: datetime
    source: str
    unit: str
    asset: Optional[str] = None
    def __post_init__(self):
        if self.observed_at.tzinfo is None:
            raise ValueError('observed_at must be timezone-aware')
        if not self.metric or not self.source or not self.unit:
            raise ValueError('metric, source and unit are required')

@dataclass(frozen=True)
class Signal:
    key: str
    status: str
    value: Optional[float]
    summary: str
    observed_at: Optional[datetime]
    source: Optional[str]
    stale: bool = False

def _stale(row, now, max_age):
    return now - row.observed_at > max_age

def flow_signal(rows: Sequence[Observation], asset: str, days: int = 7, now=None):
    now = now or datetime.now(timezone.utc)
    selected = [r for r in rows if r.metric == 'etf_net_flow_usd' and r.asset == asset]
    key = '{}_etf_flow_{}d'.format(asset.lower(), days)
    if not selected:
        return Signal(key, 'unknown', None, 'No ETF flow observations.', None, None)
    latest = max(selected, key=lambda r: r.observed_at)
    stale = _stale(latest, now, timedelta(days=4))
    values = [r.value for r in selected if now - timedelta(days=days) <= r.observed_at <= now]
    value = sum(values) if values else None
    status = 'stale' if stale else ('unknown' if value is None else 'positive' if value > 0 else 'negative' if value < 0 else 'neutral')
    summary = 'ETF flow data stale or unavailable.' if status in ('stale','unknown') else '{}-day net flows: {:+,.0f} USD.'.format(days, value)
    return Signal(key, status, value, summary, latest.observed_at, latest.source, stale)

def stablecoin_supply_signal(rows: Sequence[Observation], days=7, now=None):
    now = now or datetime.now(timezone.utc)
    points = sorted([r for r in rows if r.metric == 'stablecoin_supply_usd' and r.asset is None], key=lambda r:r.observed_at)
    key = 'stablecoin_supply_{}d'.format(days)
    if len(points) < 2:
        return Signal(key, 'unknown', None, 'Insufficient stablecoin supply history.', None, None)
    latest = points[-1]
    baseline = max([p for p in points if p.observed_at <= latest.observed_at-timedelta(days=days)], key=lambda p:p.observed_at, default=None)
    stale = _stale(latest, now, timedelta(days=3))
    if baseline is None or baseline.value == 0:
        return Signal(key, 'unknown', None, 'No comparable supply baseline.', latest.observed_at, latest.source, stale)
    change = (latest.value / baseline.value - 1) * 100
    status = 'stale' if stale else ('positive' if change > 0 else 'negative' if change < 0 else 'neutral')
    return Signal(key, status, change, 'Stablecoin supply change: {:+.2f}% over {} days.'.format(change, days), latest.observed_at, latest.source, stale)

def relative_strength_signal(rows: Sequence[Observation], asset: str, benchmark='BTC', days=30, now=None):
    now = now or datetime.now(timezone.utc)
    key = '{}_vs_{}_{}d'.format(asset.lower(), benchmark.lower(), days)
    cutoff = now-timedelta(days=days)
    prices = [r for r in rows if r.metric == 'spot_price_usd' and r.asset in (asset, benchmark)]
    start, end = {}, {}
    for symbol in (asset, benchmark):
        series = sorted([r for r in prices if r.asset == symbol], key=lambda r:r.observed_at)
        eligible = [r for r in series if r.observed_at <= cutoff]
        if not series or not eligible or eligible[-1].value == 0:
            return Signal(key, 'unknown', None, 'Insufficient matched daily price history.', None, None)
        start[symbol], end[symbol] = eligible[-1], series[-1]
    stale = any(_stale(end[s], now, timedelta(hours=36)) for s in end)
    ra = end[asset].value/start[asset].value-1
    rb = end[benchmark].value/start[benchmark].value-1
    excess = (ra-rb)*100
    status = 'stale' if stale else ('outperforming' if excess > 0 else 'underperforming' if excess < 0 else 'neutral')
    summary = '{} {}d return {:+.2f}% vs {} {:+.2f}%; excess {:+.2f} pp.'.format(asset, days, ra*100, benchmark, rb*100, excess)
    return Signal(key, status, excess, summary, min(end[s].observed_at for s in end), end[asset].source, stale)

def buyback_signal(rows: Sequence[Observation], asset: str, now=None):
    now = now or datetime.now(timezone.utc)
    key = '{}_buyback'.format(asset.lower())
    selected = [r for r in rows if r.metric == 'buyback_usd' and r.asset == asset]
    if not selected:
        return Signal(key, 'unknown', None, 'No verified executed-buyback observations.', None, None)
    latest = max(selected, key=lambda r:r.observed_at)
    stale = _stale(latest, now, timedelta(days=3))
    return Signal(key, 'stale' if stale else 'positive' if latest.value > 0 else 'neutral', latest.value, 'Executed {} buyback: ${:,.0f}.'.format(asset, latest.value), latest.observed_at, latest.source, stale)

def build_crypto_signals(rows: Sequence[Observation], now=None):
    now = now or datetime.now(timezone.utc)
    signals = [flow_signal(rows, a, 7, now) for a in ('BTC','ETH','SOL')]
    signals += [stablecoin_supply_signal(rows, d, now) for d in (7,30)]
    for a in ('ETH','SOL'):
        signals += [relative_strength_signal(rows, a, 'BTC', d, now) for d in (7,30)]
    signals += [buyback_signal(rows, a, now) for a in ('HYPE','AAVE')]
    return signals
