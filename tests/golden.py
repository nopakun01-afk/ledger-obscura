"""Golden-master regression for the scan formula (PROTOCOL.md section 3).

The reference is a real, already-committed scan: commit PINNED_SHA contains the raw SET tables
(data/raw/), the history, the config and the data.json the scanner produced from them.
We re-run today's code on those exact inputs and expect the same result. No network needed.

If you change the formula ON PURPOSE (an L3 change): bump formulaVersion in config.json, then
move PINNED_SHA to a scan made by the new code and regenerate expected_line text:
    python tests/golden.py --write
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

PINNED_SHA = "031d026f5b37b1f8ba91cc8033a5bf6bf04d6580"   # "Update SET scan 2026-12-15", data date 2026-12-14
DATA_DATE = datetime.date(2026, 12, 14)
WATCH = {"PTT", "KBANK", "ADVANC", "BTS"}                    # fixed watchlist for the LINE text
EXPECTED_LINE = os.path.join(ROOT, "tests", "expected_line_2026-12-14.txt")
PRICE_KEYS = ("close", "chgPct", "volume", "volRatio", "tradeValueM", "avgVol20")
CHECK_KEYS = ("tags", "confirmed", "eligible", "nvdrNet", "nvdrPct", "shortPct", "shortOutPct",
              "nvdrValueM", "daysToCover", "nvdrStreak", "nvdr5", "nvdr5ValueM", "shortFadeStreak", "newTags")


def git_show(path):
    return subprocess.run(["git", "-C", ROOT, "show", f"{PINNED_SHA}:{path}"],
                          check=True, capture_output=True, text=True).stdout


def compute():
    """Re-run the scan pipeline (minus network) on the pinned inputs."""
    import pandas as pd
    import scanner

    cfg = json.loads(git_show("config.json"))
    ref = json.loads(git_show("data.json"))
    nv = json.loads(git_show(f"data/raw/{DATA_DATE}/set_nvdr.json"))["rows"]
    sh = json.loads(git_show(f"data/raw/{DATA_DATE}/set_short.json"))["rows"]

    nvdr_clean, short_clean = scanner.parse_nvdr_rows(nv), scanner.parse_short_rows(sh)
    # same merge as scanner.run()
    merged = pd.merge(nvdr_clean, short_clean, on="symbol", how="outer").fillna(0)
    for col in ("nvdrNet", "shortVol", "shortOutVol"):
        merged[col] = merged[col].astype(int)
    for col in ("nvdrPct", "shortPct", "shortOutPct"):
        merged[col] = merged[col].astype(float).round(2)

    # prices exactly as Yahoo returned them that day (stored in the reference data.json)
    prices = {s["symbol"]: {k: s.get(k) for k in PRICE_KEYS}
              for s in ref["stocks"] if s.get("close") is not None}

    with tempfile.TemporaryDirectory() as tmp:
        hist_dir = os.path.join(tmp, "history")
        os.makedirs(hist_dir)
        for name in ("2026-12-11.json",):
            with open(os.path.join(hist_dir, name), "w", encoding="utf-8") as f:
                f.write(git_show(f"history/{name}"))
        old = scanner.HISTORY_DIR
        scanner.HISTORY_DIR = hist_dir
        try:
            history = scanner.load_history(DATA_DATE, cfg.get("historyDays", 10))
        finally:
            scanner.HISTORY_DIR = old

    stocks, basis, _ = scanner.build_stocks(merged, prices, history, cfg)
    lists = scanner.bucket_lists(stocks, basis)
    text = scanner.build_rich_text(lists, stocks, WATCH, basis, cfg, scanner.thai_date_str(DATA_DATE), len(history) + 1)
    return ref, stocks, lists, basis, text


if __name__ == "__main__" and "--write" in sys.argv:
    _, _, _, _, text = compute()
    with open(EXPECTED_LINE, "w", encoding="utf-8") as f:
        f.write(text)
    print("wrote", EXPECTED_LINE)
