import pandas as pd
import numpy as np

def enrich(candles: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    df = candles.copy().sort_values("timestamp").reset_index(drop=True)
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    typical = (df["high"] + df["low"] + df["close"]) / 3
    df["vwap"] = (typical * df["volume"]).cumsum() / df["volume"].replace(0, np.nan).cumsum()

    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(cfg["strategy"]["rsi_period"]).mean()
    loss = (-delta.clip(upper=0)).rolling(cfg["strategy"]["rsi_period"]).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))
    df["rsi"] = df["rsi"].fillna(50)

    fast, slow = cfg["strategy"]["ema_fast"], cfg["strategy"]["ema_slow"]
    df["ema_fast"] = df["close"].ewm(span=fast, adjust=False).mean()
    df["ema_slow"] = df["close"].ewm(span=slow, adjust=False).mean()
    n = cfg["strategy"]["relative_volume_lookback"]
    df["volume_avg"] = df["volume"].rolling(n).mean()
    df["relative_volume"] = df["volume"] / df["volume_avg"].replace(0, np.nan)
    df["relative_volume"] = df["relative_volume"].replace([np.inf, -np.inf], np.nan).fillna(0)
    return df

def opening_range(df: pd.DataFrame, cfg: dict):
    ts = pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(cfg["timezone"])
    start = cfg["strategy"]["opening_range_start"]
    end = cfg["strategy"]["opening_range_end"]
    mins = ts.dt.strftime("%H:%M")
    mask = (mins >= start) & (mins < end)
    if not mask.any():
        return None, None
    return float(df.loc[mask, "high"].max()), float(df.loc[mask, "low"].min())

def evaluate(df: pd.DataFrame, cfg: dict) -> dict:
    if len(df) < max(cfg["strategy"]["ema_slow"], cfg["strategy"]["rsi_period"]) + 2:
        return {"direction": "FLAT", "score": 0, "reason": "Insufficient candles"}
    row, prev = df.iloc[-1], df.iloc[-2]
    or_high, or_low = opening_range(df, cfg)
    if or_high is None:
        return {"direction": "FLAT", "score": 0, "reason": "Opening range not available"}
    checks = {
        "vwap": "CALL" if row.close > row.vwap else "PUT" if row.close < row.vwap else "FLAT",
        "rsi": "CALL" if row.rsi >= 55 else "PUT" if row.rsi <= 45 else "FLAT",
        "ema": "CALL" if row.ema_fast > row.ema_slow else "PUT" if row.ema_fast < row.ema_slow else "FLAT",
        "relative_volume": "CALL" if row.relative_volume >= 1.2 and row.close > row.open else
                           "PUT" if row.relative_volume >= 1.2 and row.close < row.open else "FLAT",
        "opening_range": "CALL" if row.close > or_high and prev.close <= or_high else
                         "PUT" if row.close < or_low and prev.close >= or_low else "FLAT",
    }
    calls = sum(v == "CALL" for v in checks.values())
    puts = sum(v == "PUT" for v in checks.values())
    minimum = cfg["strategy"]["min_agreeing_signals"]
    direction = "CALL" if calls >= minimum else "PUT" if puts >= minimum else "FLAT"
    if cfg["strategy"]["require_vwap_confirmation"] and direction != checks["vwap"]:
        direction = "FLAT"
    return {
        "direction": direction,
        "score": max(calls, puts),
        "checks": checks,
        "opening_range_high": or_high,
        "opening_range_low": or_low,
        "price": float(row.close),
        "vwap": float(row.vwap),
        "rsi": float(row.rsi),
        "ema_fast": float(row.ema_fast),
        "ema_slow": float(row.ema_slow),
        "relative_volume": float(row.relative_volume),
        "timestamp": str(row.timestamp),
        "reason": "Signal threshold met" if direction != "FLAT" else "No qualifying multi-indicator setup",
    }
