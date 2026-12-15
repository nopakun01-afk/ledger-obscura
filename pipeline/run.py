"""Orchestration: full scan, midday price refresh, owner-alert test. Called by scanner.py.

Environment (set by .github/workflows/update_set.yml):
    NO_ALERT=true          evening run: update data/web only, never push to LINE
    PRICE_ONLY=true        midday run: refresh latest prices in data.json only (no SET scrape, no history, no LINE)
    FORCE_ALERT=true       resend LINE even if already sent for this data date
    TEST_OWNER_ALERT=true  only send a test message to the owner's LINE
"""
import datetime
import os
import traceback

from . import common
from .common import BKK_TZ, BUCKETS, env_flag, is_derivative, load_json, thai_date_str
from .features import load_history, merge_tables
from .fetch import fetch_prices, fetch_set_tables
from .notify import load_watchlist, send_failure_alert, send_line_summary, send_owner_test
from .publish import attach_live, build_payload, write_data, write_history
from .signals import bucket_lists, build_stocks
from .validate import check_nvdr_rows, resolve_data_date

NO_ALERT = env_flag("NO_ALERT")
PRICE_ONLY = env_flag("PRICE_ONLY")


def run_price_only():
    payload = load_json(common.DATA_PATH, None)
    if not payload or not payload.get("stocks"):
        raise ValueError("data.json has no stocks; run a full scan first")
    attach_live(payload, [s["symbol"] for s in payload["stocks"] if not is_derivative(s["symbol"])])
    if not payload.get("live_at"):
        raise ValueError("No live prices from Yahoo")
    write_data(payload)


def run():
    cfg = load_json(common.CONFIG_PATH, {})
    watch = load_watchlist()
    now_bkk = datetime.datetime.now(BKK_TZ)

    # 1 fetch + 2 validate
    nvdr_clean, short_clean, data_date = fetch_set_tables()
    check_nvdr_rows(nvdr_clean, cfg)
    data_date = resolve_data_date(data_date, now_bkk)

    # 3 features + 4 signals
    merged = merge_tables(nvdr_clean, short_clean)
    scan_syms = [s for s in merged["symbol"] if not is_derivative(s)]
    prices = fetch_prices(scan_syms, data_date)
    history = load_history(data_date, cfg.get("historyDays", 10))
    stocks, basis, _ = build_stocks(merged, prices, history, cfg)
    lists = bucket_lists(stocks, basis)
    history_days = len(history) + 1

    for b, *_ in BUCKETS:
        print(f"{b}: {[s['symbol'] for s in lists[b][:10]]}")

    # 5 publish (history snapshot for multi-day formulas)
    write_history(stocks, data_date, cfg)

    prev = load_json(common.DATA_PATH, {})
    already_sent = prev.get("alerted_date") == data_date.isoformat()
    force = env_flag("FORCE_ALERT")

    counts = {"nvdr": int(len(nvdr_clean)), "short": int(len(short_clean)), "prices": len(prices)}
    payload = build_payload(cfg, now_bkk, data_date, basis, history_days, counts, prev.get("alerted_date"), stocks)

    attach_live(payload, scan_syms)

    # 6 notify
    if NO_ALERT or (already_sent and not force):
        print("NO_ALERT set (evening run); skipping LINE" if NO_ALERT else f"LINE already sent for {data_date}; skipping (set FORCE_ALERT=1 to resend)")
    else:
        status = send_line_summary(lists, stocks, watch, basis, cfg, thai_date_str(data_date), history_days)
        if status == 200:
            payload["alerted_date"] = data_date.isoformat()

    write_data(payload)


def main():
    owner = os.environ.get("LINE_OWNER_ID", "").strip()
    if env_flag("TEST_OWNER_ALERT"):
        send_owner_test()
        return
    try:
        run_price_only() if PRICE_ONLY else run()
    except Exception as e:
        traceback.print_exc()
        mode = "รอบเที่ยง (ราคา)" if PRICE_ONLY else "รอบเย็น" if NO_ALERT else "รอบหลัก"
        send_failure_alert(e, mode, owner, customer_fallback=not (NO_ALERT or PRICE_ONLY))
        raise
