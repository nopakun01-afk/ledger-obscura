"""Stage 3 - features: merge SET tables, add prices and per-stock / multi-day metrics.
No formula thresholds live here except liquidity (eligible); classification is in signals.py."""
import glob
import os

import pandas as pd

from . import common
from .common import is_derivative, load_json, r2


def merge_tables(nvdr_clean, short_clean):
    merged = pd.merge(nvdr_clean, short_clean, on="symbol", how="outer").fillna(0)
    for col in ("nvdrNet", "shortVol", "shortOutVol"):
        merged[col] = merged[col].astype(int)
    for col in ("nvdrPct", "shortPct", "shortOutPct"):
        merged[col] = merged[col].astype(float).round(2)
    return merged


def load_history(before_date, days, history_dir=None):
    files = sorted(glob.glob(os.path.join(history_dir or common.HISTORY_DIR, "*.json")))
    hist = []
    for path in files:
        d = os.path.basename(path)[:-5]
        if d < before_date.isoformat():
            snap = load_json(path, None)
            if snap and snap.get("stocks"):
                hist.append((d, {s["symbol"]: s for s in snap["stocks"]}))
    return hist[-(days - 1):] if days > 1 else []


def stock_rows(merged, prices, t):
    """One dict per symbol: SET fields + price fields + days to cover, NVDR value, eligible."""
    stocks = []
    for rec in merged.to_dict(orient="records"):
        p = prices.get(rec["symbol"], {})
        s = {**rec, **{k: p.get(k) for k in ("close", "chgPct", "volume", "volRatio", "tradeValueM", "avgVol20")}}
        # Days to cover = outstanding short shares / average daily volume (20 days)
        s["daysToCover"] = (round(s["shortOutVol"] / s["avgVol20"], 2)
                            if s.get("avgVol20") and s.get("shortOutVol") else None)
        s["nvdrValueM"] = r2(s["nvdrNet"] * s["close"] / 1e6) if s.get("close") is not None else None
        liquid = s.get("tradeValueM") is None or s["tradeValueM"] >= t["minTradeValueM"]
        s["eligible"] = (not is_derivative(s["symbol"])) and liquid
        stocks.append(s)
    return stocks


def add_multiday_metrics(stocks, history):
    """history: list of (date, {symbol: rec}) oldest -> newest, excluding today."""
    for s in stocks:
        series = [h.get(s["symbol"]) for _, h in history] + [s]
        # NVDR net buy streak (ending today)
        streak = 0
        for rec in reversed(series):
            if rec and rec.get("nvdrNet", 0) > 0:
                streak += 1
            else:
                break
        # % short falling streak (each day lower than the day before)
        fade = 0
        for i in range(len(series) - 1, 0, -1):
            cur, prev = series[i], series[i - 1]
            if cur and prev and prev.get("shortOutVol", 0) > 0 and cur.get("shortOutVol", 0) < prev["shortOutVol"]:
                fade += 1
            else:
                break
        last5 = [r for r in series[-5:] if r]
        nvdr5 = sum(r.get("nvdrNet", 0) for r in last5)
        val5 = None
        if s.get("close") is not None:
            val5 = sum(r.get("nvdrNet", 0) * (r.get("close") or s["close"]) for r in last5) / 1e6
        prev = series[-2] if len(series) >= 2 else None
        s.update({
            "nvdrStreak": streak,
            "shortFadeStreak": fade,
            "nvdr5": int(nvdr5),
            "nvdr5ValueM": r2(val5),
            "prevShortPct": prev.get("shortPct") if prev else None,
            "fadeFromOutPct": series[-1 - fade].get("shortOutPct") if fade and series[-1 - fade] else None,
            "prevTags": prev.get("tags", []) if prev else [],
        })


def nvdr_metric(s, basis):
    """NVDR net in millions of baht (basis=value) or millions of shares (basis=shares)."""
    if basis == "value":
        return s.get("nvdrValueM")
    return s["nvdrNet"] / 1e6


def nvdr5_metric(s, basis):
    if basis == "value":
        return s.get("nvdr5ValueM")
    return s["nvdr5"] / 1e6
