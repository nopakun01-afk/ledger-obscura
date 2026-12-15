"""Constants, file paths and small helpers shared by every pipeline stage."""
import datetime
import json
import os
import re

import pandas as pd

NVDR_URL = "https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock"
SHORT_URL = "https://www.set.or.th/th/market/statistics/short-sales/total-short-sales"
DASHBOARD_URL = "https://ledgerobscura.com/"

CONFIG_PATH = "config.json"
WATCHLIST_PATH = "watchlist.json"
WATCHLIST_TXT = "watchlist.txt"
DATA_PATH = "data.json"
HISTORY_DIR = "history"
# Data contract version of data.json (ARCHITECTURE.md section 4) - bump only when renaming/removing fields
SCHEMA_VERSION = 1
# Raw SET tables exactly as scraped, one folder per data date (never edited; lets any formula be re-run on past days)
RAW_DIR = os.path.join("data", "raw")

BKK_TZ = datetime.timezone(datetime.timedelta(hours=7))
BAD_SYMBOLS = {"NVDR", "LOCAL", "TOTAL", "BUY", "SELL", "NET", "SYMBOL", "NAN", "NONE"}
# Warrants (-W1), foreign board (-F), NVDR (-R), preferred (-P), DRs (AAPL80 / AAPL01 ...)
DERIVATIVE_RE = re.compile(r"(-W\d*|-F|-R|-P|-Q)$|\d{2}$")

THAI_MONTHS = {
    "ม.ค.": 1, "ก.พ.": 2, "มี.ค.": 3, "เม.ย.": 4, "พ.ค.": 5, "มิ.ย.": 6,
    "ก.ค.": 7, "ส.ค.": 8, "ก.ย.": 9, "ต.ค.": 10, "พ.ย.": 11, "ธ.ค.": 12,
}

BUCKETS = [
    # key, emoji, title, colour (LINE Flex)
    ("rebound", "🚀", "Short Covering Rebound", "#0284c7"),
    ("accum", "💎", "Smart Money Accum", "#059669"),
    ("flow", "📈", "Multi-day Flow", "#7c3aed"),
    ("fade", "📉", "Short ลดต่อเนื่อง", "#d97706"),
    ("danger", "⚠️", "Heavy Distribution", "#e11d48"),
]


def env_flag(name):
    return os.environ.get(name, "").lower() in ("1", "true", "yes")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def is_valid_symbol(val):
    s = str(val).strip()
    if not s or s.upper() in BAD_SYMBOLS:
        return False
    return bool(re.match(r"^[A-Za-z0-9&._-]{1,15}$", s) and re.search(r"[A-Za-z]", s))


def is_derivative(sym):
    return bool(DERIVATIVE_RE.search(sym))


def parse_num(val):
    s = str(val).replace(",", "").replace("%", "").strip()
    if s in ("", "-", "nan", "None"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def split_parts(cell):
    return [p for p in re.split(r"\s+", str(cell).strip()) if p]


def parse_thai_date(text):
    """'11 ธ.ค. 2569' -> date(2026, 12, 11)"""
    m = re.search(r"(\d{1,2})\s*([ก-๙]{1,3}\.[ก-๙]{1,2}\.)\s*(25\d\d)", text or "")
    if not m or m.group(2) not in THAI_MONTHS:
        return None
    try:
        return datetime.date(int(m.group(3)) - 543, THAI_MONTHS[m.group(2)], int(m.group(1)))
    except ValueError:
        return None


def thai_date_str(d):
    return f"{d.day:02d}/{d.month:02d}/{d.year + 543}"


def thai_stamp(now):
    """datetime -> 'DD/MM/BBBB HH:MM' (Buddhist year), as shown on the website."""
    return f"{now.strftime('%d/%m')}/{now.year + 543} {now.strftime('%H:%M')}"


def r2(x):
    return None if x is None or pd.isna(x) else round(float(x), 2)
