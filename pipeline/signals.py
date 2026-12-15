"""Stage 4 - signals: the scan formula (formulaVersion in config.json).
Changing anything here is an L3 change (PROTOCOL.md): owner approval + backtest + shadow,
The website shows s["tags"] / s["confirmed"] from data.json (step F); only the owner's trial sliders on /admin/
use a copy of this formula (trialClassify in index.html) - update it too, test_web_smoke.py checks they agree."""
from .common import BUCKETS
from .features import add_multiday_metrics, nvdr5_metric, nvdr_metric, stock_rows


def thresholds(cfg, prices):
    """Thresholds and NVDR basis: baht value when prices exist, share count otherwise."""
    t = dict(cfg["thresholds"])
    basis = "value" if prices else "shares"
    if basis == "shares":
        t.update(cfg.get("shareFallback", {}))
    return t, basis


def classify(s, t, basis):
    tags = []
    if not s["eligible"]:
        return tags
    n, n5, sp = nvdr_metric(s, basis), nvdr5_metric(s, basis), s["shortPct"]
    if n is not None:
        if sp >= t["reboundShortMin"] and n > t["reboundNvdrMinM"]:
            tags.append("rebound")
        if n > t["accumNvdrMinM"] and sp < t["accumShortMax"]:
            tags.append("accum")
        if n < t["dangerNvdrMaxM"] and sp >= t["dangerShortMin"]:
            tags.append("danger")
    if n5 is not None and s["nvdrStreak"] >= t["flowStreakMin"] and n5 > t["flowNvdr5MinM"]:
        tags.append("flow")
    if s["shortFadeStreak"] >= t["fadeStreakMin"] and (s.get("fadeFromOutPct") or 0) >= t["fadeOutPctMin"]:
        tags.append("fade")
    return tags


def price_confirmed(s, t):
    return (s.get("chgPct") is not None and s["chgPct"] > 0
            and s.get("volRatio") is not None and s["volRatio"] >= t["confirmVolRatio"])


def build_stocks(merged, prices, history, cfg):
    t, basis = thresholds(cfg, prices)
    stocks = stock_rows(merged, prices, t)
    add_multiday_metrics(stocks, history)
    for s in stocks:
        s["tags"] = classify(s, t, basis)
        s["confirmed"] = price_confirmed(s, t)
        s["newTags"] = [x for x in s["tags"] if history and x not in s["prevTags"]]
        del s["prevTags"]
    return stocks, basis, t


def bucket_lists(stocks, basis):
    def key(s):
        return nvdr_metric(s, basis) or 0

    lists = {}
    for b, *_ in BUCKETS:
        rows = [s for s in stocks if b in s["tags"]]
        if b == "danger":
            rows.sort(key=key)
        elif b == "flow":
            rows.sort(key=lambda s: -(nvdr5_metric(s, basis) or 0))
        elif b == "fade":
            rows.sort(key=lambda s: (-s["shortFadeStreak"], -(s.get("fadeFromOutPct") or 0)))
        elif b == "rebound":
            # price-confirmed first, then the most crowded shorts (days to cover), then NVDR size
            rows.sort(key=lambda s: (not s["confirmed"], -(s.get("daysToCover") or 0), -key(s)))
        else:
            # price-confirmed first, then by NVDR size
            rows.sort(key=lambda s: (not s["confirmed"], -key(s)))
        lists[b] = rows
    return lists
