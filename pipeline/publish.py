"""Stage 5 - publish: history snapshot (multi-day formulas), data.json (data contract, ARCHITECTURE.md
section 4) and live prices. Field names in data.json must never be renamed or removed."""
import datetime
import json
import os

from . import common
from .common import BKK_TZ, SCHEMA_VERSION, thai_date_str, thai_stamp
from .fetch import fetch_live

HISTORY_KEYS = ("symbol", "nvdrNet", "nvdrPct", "shortVol", "shortPct", "shortOutVol", "shortOutPct", "close", "tags")


def write_history(stocks, data_date, cfg, history_dir=None):
    history_dir = history_dir or common.HISTORY_DIR
    os.makedirs(history_dir, exist_ok=True)
    with open(os.path.join(history_dir, f"{data_date.isoformat()}.json"), "w", encoding="utf-8") as f:
        json.dump({"date": data_date.isoformat(), "formulaVersion": cfg.get("formulaVersion", "v1.0"),
                   "stocks": [{k: s.get(k) for k in HISTORY_KEYS} for s in stocks]},
                  f, ensure_ascii=False)


def build_payload(cfg, now_bkk, data_date, basis, history_days, counts, alerted_date, stocks):
    return {
        "schemaVersion": SCHEMA_VERSION,
        "formulaVersion": cfg.get("formulaVersion", "v1.0"),
        "updated_at": thai_stamp(now_bkk),
        "data_date": data_date.isoformat(),
        "data_date_th": thai_date_str(data_date),
        "basis": basis,
        "history_days": history_days,
        "counts": counts,
        "alerted_date": alerted_date,
        "stocks": stocks,
    }


def attach_live(payload, symbols):
    live = fetch_live(symbols)
    if not live:
        return
    for s in payload["stocks"]:
        s["live"] = live.get(s["symbol"])
    payload["live_at"] = thai_stamp(datetime.datetime.now(BKK_TZ))


def write_data(payload, path=None):
    with open(path or common.DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
