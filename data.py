import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

def load_csv(path):
    df = pd.read_csv(path)
    required = {"timestamp","open","high","low","close","volume"}
    missing = required - set(df.columns)
    if missing: raise ValueError(f"CSV missing columns: {sorted(missing)}")
    return df

def demo_candles(cfg, count=90):
    """Synthetic candles for UI wiring only. Never treat these as live market data."""
    tz = ZoneInfo(cfg["timezone"])
    now = datetime.now(tz).replace(hour=11, minute=0, second=0, microsecond=0)
    start = now.replace(hour=9, minute=30)
    rng = np.random.default_rng(17)
    prices = 600 + np.cumsum(rng.normal(0.015, 0.12, count))
    rows = []
    for i, p in enumerate(prices):
        ts = start + timedelta(minutes=i)
        o = p + rng.normal(0, .04)
        c = p
        rows.append({"timestamp":ts.isoformat(),"open":o,"high":max(o,c)+.04,"low":min(o,c)-.04,
                     "close":c,"volume":int(rng.integers(500,2500))})
    return pd.DataFrame(rows)
