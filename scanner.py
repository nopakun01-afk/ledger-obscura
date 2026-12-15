"""Entry point used by .github/workflows/update_set.yml (`python scanner.py`).

All the code now lives in pipeline/ (ARCHITECTURE.md step E): fetch -> validate -> features ->
signals -> publish -> notify, orchestrated by pipeline/run.py. This file only calls it, and
re-exports the old names so tests/ and any old script that does `import scanner` keep working.
"""
from pipeline import features as _features
from pipeline.common import (BAD_SYMBOLS, BKK_TZ, BUCKETS, CONFIG_PATH, DASHBOARD_URL, DATA_PATH,  # noqa: F401
                             DERIVATIVE_RE, HISTORY_DIR, NVDR_URL, RAW_DIR, SCHEMA_VERSION, SHORT_URL,
                             THAI_MONTHS, WATCHLIST_PATH, WATCHLIST_TXT, is_derivative, is_valid_symbol,
                             load_json, parse_num, parse_thai_date, r2, split_parts, thai_date_str)
from pipeline.features import add_multiday_metrics, merge_tables, nvdr5_metric, nvdr_metric  # noqa: F401
from pipeline.fetch import (extract_table_rows, fetch_live, fetch_prices, fetch_set_tables,  # noqa: F401
                            parse_nvdr_rows, parse_short_rows, save_raw)
from pipeline.notify import (build_flex, build_rich_text, build_short_text, flex_text, fmt_dtc,  # noqa: F401
                             fmt_m, line_push, load_watchlist, row_detail, send_line_summary)
from pipeline.publish import attach_live  # noqa: F401
from pipeline.run import NO_ALERT, PRICE_ONLY, main, run, run_price_only  # noqa: F401
from pipeline.signals import bucket_lists, build_stocks, classify, price_confirmed  # noqa: F401


def load_history(before_date, days):
    # reads scanner.HISTORY_DIR at call time (tests/golden.py points it at a temp folder)
    return _features.load_history(before_date, days, HISTORY_DIR)


if __name__ == "__main__":
    main()
