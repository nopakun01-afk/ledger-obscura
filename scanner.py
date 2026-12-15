import datetime
import glob
import json
import os
import re
import traceback

import pandas as pd
import requests

NVDR_URL = "https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock"
SHORT_URL = "https://www.set.or.th/th/market/statistics/short-sales/total-short-sales"
DASHBOARD_URL = "https://ledgerobscura.com/"

CONFIG_PATH = "config.json"
WATCHLIST_PATH = "watchlist.json"
WATCHLIST_TXT = "watchlist.txt"
DATA_PATH = "data.json"
HISTORY_DIR = "history"
# Evening run sets NO_ALERT=true: update data/web only, never push to LINE
NO_ALERT = os.environ.get("NO_ALERT", "").lower() in ("1", "true", "yes")
# Midday run sets PRICE_ONLY=true: refresh latest prices in data.json only (no SET scrape, no history, no LINE)
PRICE_ONLY = os.environ.get("PRICE_ONLY", "").lower() in ("1", "true", "yes")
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


# ----------------------------------------------------------------- helpers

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


def r2(x):
    return None if x is None or pd.isna(x) else round(float(x), 2)


# ----------------------------------------------------------------- SET scrape

def extract_table_rows(page, url, min_tables=1):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector("table tbody tr", timeout=45000)
    if min_tables > 1:
        try:
            page.wait_for_function(
                f"() => document.querySelectorAll('table').length >= {min_tables}",
                timeout=15000,
            )
        except Exception:
            pass
    page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
    page.wait_for_timeout(2500)

    # SET tables nest a small Local/NVDR/Total table inside some cells.
    # Read only each table's OWN rows and cells (":scope >"), otherwise the
    # nested <td>s get mixed in and every column after them shifts.
    def best_table_rows():
        tables = page.evaluate(
            """() => Array.from(document.querySelectorAll('table')).map(tbl =>
                Array.from(tbl.querySelectorAll(':scope > tbody > tr')).map(tr =>
                    Array.from(tr.querySelectorAll(':scope > td')).map(td => td.innerText.trim())
                ).filter(r => r.length >= 3)
            )"""
        )
        best, best_score = [], 0
        for rows in tables:
            score = sum(1 for r in rows if is_valid_symbol(r[0].splitlines()[0]))
            if score > best_score:
                best_score, best = score, rows
        return best, len(tables)

    header_text = page.evaluate(
        "() => Array.from(document.querySelectorAll('thead, h1, h2, h3, .set-pagination')).map(e => e.innerText).join(' ')"
    )

    # Some SET tables are paginated (e.g. NVDR: 100 rows/page). Click "next" until the last page.
    best_rows, n_tables = best_table_rows()
    seen = {r[0].splitlines()[0].strip() for r in best_rows}
    for _ in range(30):
        nxt = page.locator(".page-item.page-link__next").first
        try:
            if nxt.count() == 0 or "disabled" in (nxt.get_attribute("class") or ""):
                break
            before = best_rows[-1][0] if best_rows else ""
            first_before = page.evaluate(
                "() => (document.querySelector('table > tbody > tr > td') || {}).innerText || ''")
            target = nxt.locator("button, a").first
            (target if target.count() else nxt).click(timeout=5000)
            page.wait_for_function(
                "(prev) => ((document.querySelector('table > tbody > tr > td') || {}).innerText || '') !== prev",
                arg=first_before, timeout=15000)
            page.wait_for_timeout(500)
        except Exception as e:
            print("Pagination stopped:", e)
            break
        rows, _ = best_table_rows()
        new_rows = [r for r in rows if r[0].splitlines()[0].strip() not in seen]
        if not new_rows:
            break
        seen.update(r[0].splitlines()[0].strip() for r in new_rows)
        best_rows += new_rows
    m = re.search(r"จาก\s*([\d,]+)\s*รายการ|of\s*([\d,]+)", header_text or "")
    expected = int((m.group(1) or m.group(2)).replace(",", "")) if m else None
    print(f"{url}: {len(best_rows)} rows" + (f" (page says {expected})" if expected else ""))
    tables = [None] * n_tables

    if not best_rows:
        raise ValueError(f"Stock table rows not found on {url} (tables={len(tables)})")
    return best_rows, header_text


def parse_nvdr_rows(rows):
    # Direct cells: [Symbol, "Buy Sell Total Net" (nested), % of total value]
    records = []
    for r in rows:
        sym = r[0].splitlines()[0].strip()
        if not is_valid_symbol(sym):
            continue
        nums = split_parts(" ".join(r[1:-1]))
        records.append({
            "symbol": sym,
            "nvdrNet": int(round(parse_num(nums[3]) if len(nums) >= 4 else 0.0)),
            "nvdrPct": round(parse_num(r[-1]), 2),
        })
    return pd.DataFrame(records, columns=["symbol", "nvdrNet", "nvdrPct"]).drop_duplicates(subset=["symbol"])


def parse_short_rows(rows):
    # Direct cells: [Symbol, "Local NVDR Total" short vol (nested), Value (Baht),
    #                % short value vs total value, outstanding (nested), outstanding % of paid-up]
    records = []
    for r in rows:
        sym = r[0].splitlines()[0].strip()
        if not is_valid_symbol(sym) or len(r) < 4:
            continue
        vol_parts = split_parts(r[1])
        short_pct = parse_num(r[3])
        if short_pct > 100:
            raise ValueError(f"Short % out of range for {sym}: {r} (table layout changed?)")
        out_parts = split_parts(r[4]) if len(r) >= 6 else []
        out_pct = parse_num(r[5]) if len(r) >= 6 else 0.0
        if out_pct > 100:
            raise ValueError(f"Short interest % out of range for {sym}: {r} (table layout changed?)")
        records.append({
            "symbol": sym,
            "shortVol": int(round(parse_num(vol_parts[-1]) if vol_parts else 0.0)),
            "shortPct": round(short_pct, 2),
            # Short interest: outstanding (not yet covered) short shares at day end, and % of paid-up shares
            "shortOutVol": int(round(parse_num(out_parts[-1]) if out_parts else 0.0)),
            "shortOutPct": round(out_pct, 2),
        })
    cols = ["symbol", "shortVol", "shortPct", "shortOutVol", "shortOutPct"]
    return pd.DataFrame(records, columns=cols).drop_duplicates(subset=["symbol"])


def save_raw(data_date, tables):
    """Keep exactly what SET showed (rows + header text). Never fails the scan."""
    try:
        now = datetime.datetime.now(BKK_TZ)
        day = data_date.isoformat() if data_date else "unknown-" + now.strftime("%Y%m%d-%H%M")
        folder = os.path.join(RAW_DIR, day)
        os.makedirs(folder, exist_ok=True)
        for name, (url, head, rows) in tables.items():
            with open(os.path.join(folder, f"set_{name}.json"), "w", encoding="utf-8") as f:
                json.dump({"source": url, "fetched_at": now.isoformat(timespec="seconds"),
                           "header_text": head, "rows": rows}, f, ensure_ascii=False)
        print("Saved raw SET tables to", folder)
    except Exception as e:
        print("save_raw failed (scan continues):", e)


def fetch_set_tables():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
        try:
            context = browser.new_context(
                locale="th-TH",
                viewport={"width": 1440, "height": 900},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            )
            page = context.new_page()
            nvdr_rows, nvdr_head = extract_table_rows(page, NVDR_URL, min_tables=1)
            short_rows, short_head = extract_table_rows(page, SHORT_URL, min_tables=2)
            print("NVDR rows:", len(nvdr_rows), "sample:", nvdr_rows[0] if nvdr_rows else None)
            print("Short rows:", len(short_rows), "sample:", short_rows[0] if short_rows else None)
        finally:
            browser.close()
    data_date = parse_thai_date(short_head) or parse_thai_date(nvdr_head)
    save_raw(data_date, {"nvdr": (NVDR_URL, nvdr_head, nvdr_rows), "short": (SHORT_URL, short_head, short_rows)})
    return parse_nvdr_rows(nvdr_rows), parse_short_rows(short_rows), data_date


# ----------------------------------------------------------------- prices (Yahoo Finance)

def fetch_prices(symbols, data_date):
    """Returns {symbol: {close, chgPct, volume, volRatio, tradeValueM}} using bars up to data_date."""
    try:
        import yfinance as yf
    except ImportError:
        print("yfinance not installed; skipping price data")
        return {}

    out = {}
    tickers = {f"{s}.BK": s for s in symbols}
    names = list(tickers)
    end = (data_date + datetime.timedelta(days=1)).isoformat()
    start = (data_date - datetime.timedelta(days=45)).isoformat()
    for i in range(0, len(names), 100):
        chunk = names[i:i + 100]
        try:
            df = yf.download(chunk, start=start, end=end, interval="1d", group_by="ticker",
                             auto_adjust=False, threads=True, progress=False)
        except Exception as e:
            print("yfinance chunk failed:", e)
            continue
        if df is None or df.empty:
            continue
        for t in chunk:
            try:
                sub = df[t] if isinstance(df.columns, pd.MultiIndex) else df
                sub = sub.dropna(subset=["Close"])
                sub = sub[sub.index.date <= data_date]
                if len(sub) < 2:
                    continue
                last, prev = sub.iloc[-1], sub.iloc[-2]
                vol = float(last["Volume"] or 0)
                prior_vol = sub["Volume"].iloc[-6:-1]
                avg5 = float(prior_vol.mean()) if len(prior_vol) else 0.0
                vol20 = sub["Volume"].iloc[-20:]
                avg20 = float(vol20.mean()) if len(vol20) else 0.0
                close = float(last["Close"])
                out[tickers[t]] = {
                    "close": round(close, 2),
                    "chgPct": round((close / float(prev["Close"]) - 1) * 100, 2) if prev["Close"] else None,
                    "volume": int(vol),
                    "volRatio": round(vol / avg5, 2) if avg5 > 0 else None,
                    "avgVol20": int(avg20),
                    "tradeValueM": round(vol * close / 1e6, 2),
                    "priceDate": sub.index[-1].date().isoformat(),
                }
            except Exception:
                continue
    print(f"Price data for {len(out)}/{len(symbols)} symbols")
    return out


# ----------------------------------------------------------------- history & metrics

def load_history(before_date, days):
    files = sorted(glob.glob(os.path.join(HISTORY_DIR, "*.json")))
    hist = []
    for path in files:
        d = os.path.basename(path)[:-5]
        if d < before_date.isoformat():
            snap = load_json(path, None)
            if snap and snap.get("stocks"):
                hist.append((d, {s["symbol"]: s for s in snap["stocks"]}))
    return hist[-(days - 1):] if days > 1 else []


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
    t = dict(cfg["thresholds"])
    basis = "value" if prices else "shares"
    if basis == "shares":
        t.update(cfg.get("shareFallback", {}))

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


# ----------------------------------------------------------------- LINE

def fmt_m(v, unit):
    if v is None:
        return "-"
    return f"{v:+,.0f}M{unit}" if abs(v) >= 10 else f"{v:+,.1f}M{unit}"


def row_detail(s, bucket, basis):
    unit = "฿" if basis == "value" else "หุ้น"
    if bucket == "flow":
        parts = [f"ซื้อ {s['nvdrStreak']} วันติด", f"5วัน {fmt_m(nvdr5_metric(s, basis), unit)}"]
    elif bucket == "fade":
        parts = [f"SI {s.get('fadeFromOutPct') or 0:.2f}→{s.get('shortOutPct') or 0:.2f}%", f"ลด {s['shortFadeStreak']} วัน", fmt_dtc(s)]
    else:
        parts = [f"NVDR {fmt_m(nvdr_metric(s, basis), unit)}", f"S {s['shortPct']:.1f}%"]
        if bucket in ("rebound", "danger"):
            parts += [f"SI {s.get('shortOutPct') or 0:.2f}%", fmt_dtc(s)]
    if s.get("chgPct") is not None:
        parts.append(f"{s['chgPct']:+.1f}%")
    if bucket in ("rebound", "accum") and s["confirmed"]:
        parts.append("✅")
    return " · ".join(p for p in parts if p)


def fmt_dtc(s):
    d = s.get("daysToCover")
    return f"DTC {d:.1f}d" if d is not None else ""


def flex_text(text, **kw):
    return {"type": "text", "text": text, "wrap": True, **kw}


def build_flex(lists, stocks, watch, basis, cfg, date_str, history_days):
    top = cfg.get("lineTopN", 5)
    body = []
    for b, emoji, title, colour in BUCKETS:
        rows = lists[b][:top]
        if b in ("flow", "fade") and history_days < 3:
            continue
        body.append({"type": "box", "layout": "horizontal", "margin": "lg", "contents": [
            flex_text(f"{emoji} {title}", weight="bold", size="sm", color=colour, flex=5),
            flex_text(f"{len(lists[b])} ตัว", size="xs", color="#94a3b8", align="end", flex=2),
        ]})
        if not rows:
            body.append(flex_text("— ไม่มีหุ้นเข้าเงื่อนไข —", size="xs", color="#94a3b8", margin="sm"))
        for s in rows:
            sym = s["symbol"] + (" 🆕" if b in s["newTags"] else "")
            body.append({"type": "box", "layout": "horizontal", "margin": "sm", "contents": [
                flex_text(sym, weight="bold", size="sm", color="#0f172a", flex=3),
                flex_text(row_detail(s, b, basis), size="xs", color="#475569", flex=7, align="end"),
            ]})
        body.append({"type": "separator", "margin": "md"})

    wl = [s for s in stocks if s["symbol"] in watch]
    if wl:
        body.append(flex_text("⭐ Watchlist", weight="bold", size="sm", color="#ca8a04", margin="lg"))
        icons = {b: e for b, e, *_ in BUCKETS}
        unit = "฿" if basis == "value" else "หุ้น"
        for s in wl:
            tag_icons = "".join(icons[x] for x in s["tags"]) or "—"
            body.append({"type": "box", "layout": "horizontal", "margin": "sm", "contents": [
                flex_text(s["symbol"], weight="bold", size="sm", flex=3),
                flex_text(f"{tag_icons}  NVDR {fmt_m(nvdr_metric(s, basis), unit)} · S {s['shortPct']:.1f}% · SI {s.get('shortOutPct') or 0:.2f}%",
                          size="xs", color="#475569", flex=7, align="end"),
            ]})

    if history_days < 3:
        body.append(flex_text(f"📈 สูตรสะสมหลายวัน: กำลังเก็บข้อมูล {history_days}/3 วัน",
                              size="xxs", color="#94a3b8", margin="lg"))

    return {
        "type": "bubble",
        "size": "giga",
        "header": {"type": "box", "layout": "vertical", "backgroundColor": "#0f172a", "paddingAll": "16px", "contents": [
            flex_text("Ledger Obscura · SET Scan", weight="bold", size="lg", color="#38bdf8"),
            flex_text(f"ข้อมูลวันที่ {date_str} · ✅ = ราคาบวก + วอลุ่มเกินค่าเฉลี่ย 5 วัน",
                      size="xxs", color="#94a3b8", margin="sm"),
        ]},
        "body": {"type": "box", "layout": "vertical", "contents": body},
        "footer": {"type": "box", "layout": "vertical", "contents": [
            {"type": "button", "style": "primary", "color": "#0284c7", "height": "sm",
             "action": {"type": "uri", "label": "ดู Dashboard ทั้งหมด", "uri": DASHBOARD_URL}},
            flex_text("ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน", size="xxs", color="#94a3b8",
                      align="center", margin="sm"),
        ]},
    }


def build_short_text(lists, cfg, date_str):
    top = cfg.get("lineTopN", 5)
    lines = [f"📊 Ledger Obscura SET Scan ({date_str})"]
    for b, emoji, title, _ in BUCKETS:
        syms = [s["symbol"] + ("✅" if s["confirmed"] and b in ("rebound", "accum") else "") for s in lists[b][:top]]
        lines.append(f"{emoji} {title}: {', '.join(syms) or '-'}")
    lines.append(f"🔗 ดูทั้งหมด: {DASHBOARD_URL}")
    return "\n".join(lines)


def build_rich_text(lists, stocks, watch, basis, cfg, date_str, history_days):
    """Plain-text version of the card: forwardable/shareable in LINE."""
    top = cfg.get("lineTopN", 5)
    out = ["📊 Ledger Obscura · SET Scan", f"ข้อมูลวันที่ {date_str}", ""]
    for b, emoji, title, _ in BUCKETS:
        if b in ("flow", "fade") and history_days < 3:
            continue
        out.append(f"{emoji} {title} ({len(lists[b])})")
        rows = lists[b][:top]
        if not rows:
            out.append("  – ไม่มีหุ้นเข้าเงื่อนไข")
        for s in rows:
            new = " 🆕" if b in s["newTags"] else ""
            out.append(f"• {s['symbol']}{new}  {row_detail(s, b, basis)}")
        out.append("")

    wl = [s for s in stocks if s["symbol"] in watch]
    if wl:
        icons = {b: e for b, e, *_ in BUCKETS}
        unit = "฿" if basis == "value" else "หุ้น"
        out.append("⭐ Watchlist")
        for s in wl:
            tag_icons = "".join(icons[x] for x in s["tags"]) or "–"
            out.append(f"• {s['symbol']} {tag_icons}  NVDR {fmt_m(nvdr_metric(s, basis), unit)} · S {s['shortPct']:.1f}% · SI {s.get('shortOutPct') or 0:.2f}%")
        missing = sorted(watch - {s["symbol"] for s in stocks})
        if missing:
            out.append(f"  (ไม่มีข้อมูลวันนี้: {', '.join(missing)})")
        out.append("")

    if history_days < 3:
        out.append(f"📈 สูตรสะสมหลายวัน: กำลังเก็บข้อมูล {history_days}/3 วัน")
    out.append("✅ = ราคาบวก + วอลุ่มเกินค่าเฉลี่ย 5 วัน | 🆕 = เพิ่งเข้าเงื่อนไขวันนี้")
    out.append("S = % Short ของมูลค่าซื้อขายวันนั้น | SI = Short คงค้าง % ของหุ้นชำระแล้ว | DTC = Short คงค้าง ÷ วอลุ่มเฉลี่ย 20 วัน")
    out.append(f"🔗 ดูทั้งหมด: {DASHBOARD_URL}")
    out.append("ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน | ผู้จัดทำอาจมีสถานะในหลักทรัพย์ที่กล่าวถึง")
    return "\n".join(out)[:4900]


def line_push(messages, to=None):
    """Push to the customer target (LINE_TARGET_ID) by default, or to `to` (e.g. the owner's user ID)."""
    token = os.environ.get("LINE_CHANNEL_TOKEN", "").strip()
    target_id = (to or os.environ.get("LINE_TARGET_ID", "")).strip()
    if not token or not target_id:
        print("LINE secrets not set; skipping LINE notification.")
        return None
    resp = requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"to": target_id, "messages": messages},
        timeout=15,
    )
    print("LINE API status:", resp.status_code, resp.text[:300] if resp.status_code != 200 else "")
    return resp.status_code


def send_line_summary(lists, stocks, watch, basis, cfg, date_str, history_days):
    """cfg lineFormat: "text" (shareable, default) | "flex" (card) | "both" (card + text)."""
    fmt = cfg.get("lineFormat", "text")
    text = build_rich_text(lists, stocks, watch, basis, cfg, date_str, history_days)
    if fmt == "text":
        return line_push([{"type": "text", "text": text}])
    flex = build_flex(lists, stocks, watch, basis, cfg, date_str, history_days)
    card = {"type": "flex", "altText": build_short_text(lists, cfg, date_str)[:400], "contents": flex}
    msgs = [card, {"type": "text", "text": text}] if fmt == "both" else [card]
    status = line_push(msgs)
    if status not in (None, 200):
        print("Flex message rejected; falling back to plain text")
        status = line_push([{"type": "text", "text": text}])
    return status


def load_watchlist():
    """watchlist.txt: one symbol per line (commas/spaces also fine, # = comment). Falls back to watchlist.json."""
    try:
        with open(WATCHLIST_TXT, encoding="utf-8") as f:
            syms = []
            for line in f:
                line = line.split("#", 1)[0]
                syms += [p.strip().upper() for p in re.split(r"[,\s]+", line) if p.strip()]
            return set(syms)
    except FileNotFoundError:
        return set(s.upper() for s in load_json(WATCHLIST_PATH, {}).get("symbols", []))


# ----------------------------------------------------------------- main

def fetch_live(symbols):
    """Latest price per symbol from Yahoo (~15 min delayed): today's bar while the market is open."""
    try:
        import yfinance as yf
    except ImportError:
        return {}
    out = {}
    names = [f"{s}.BK" for s in symbols]
    for i in range(0, len(names), 100):
        chunk = names[i:i + 100]
        try:
            df = yf.download(chunk, period="5d", interval="1d", group_by="ticker",
                             auto_adjust=False, threads=True, progress=False)
        except Exception as e:
            print("yfinance live chunk failed:", e)
            continue
        if df is None or df.empty:
            continue
        for t in chunk:
            try:
                sub = df[t] if isinstance(df.columns, pd.MultiIndex) else df
                sub = sub.dropna(subset=["Close"])
                if len(sub) < 2:
                    continue
                last, prev = sub.iloc[-1], sub.iloc[-2]
                price = float(last["Close"])
                out[t[:-3]] = {
                    "price": round(price, 2),
                    "chgPct": round((price / float(prev["Close"]) - 1) * 100, 2) if prev["Close"] else None,
                    "date": sub.index[-1].date().isoformat(),
                }
            except Exception:
                continue
    print(f"Live price for {len(out)}/{len(symbols)} symbols")
    return out


def attach_live(payload, symbols):
    live = fetch_live(symbols)
    if not live:
        return
    for s in payload["stocks"]:
        s["live"] = live.get(s["symbol"])
    now = datetime.datetime.now(BKK_TZ)
    payload["live_at"] = f"{now.strftime('%d/%m')}/{now.year + 543} {now.strftime('%H:%M')}"


def run_price_only():
    payload = load_json(DATA_PATH, None)
    if not payload or not payload.get("stocks"):
        raise ValueError("data.json has no stocks; run a full scan first")
    attach_live(payload, [s["symbol"] for s in payload["stocks"] if not is_derivative(s["symbol"])])
    if not payload.get("live_at"):
        raise ValueError("No live prices from Yahoo")
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)


def run():
    cfg = load_json(CONFIG_PATH, {})
    watch = load_watchlist()
    now_bkk = datetime.datetime.now(BKK_TZ)

    nvdr_clean, short_clean, data_date = fetch_set_tables()
    if len(nvdr_clean) < cfg.get("minNvdrRows", 50):
        raise ValueError(f"NVDR table too small ({len(nvdr_clean)} rows) — page layout or 'All' button changed?")
    if data_date is None:
        print("Could not read data date from SET page; using run date")
        data_date = now_bkk.date()

    merged = pd.merge(nvdr_clean, short_clean, on="symbol", how="outer").fillna(0)
    for col in ("nvdrNet", "shortVol", "shortOutVol"):
        merged[col] = merged[col].astype(int)
    for col in ("nvdrPct", "shortPct", "shortOutPct"):
        merged[col] = merged[col].astype(float).round(2)

    scan_syms = [s for s in merged["symbol"] if not is_derivative(s)]
    prices = fetch_prices(scan_syms, data_date)
    history = load_history(data_date, cfg.get("historyDays", 10))
    stocks, basis, t = build_stocks(merged, prices, history, cfg)
    lists = bucket_lists(stocks, basis)
    history_days = len(history) + 1

    for b, *_ in BUCKETS:
        print(f"{b}: {[s['symbol'] for s in lists[b][:10]]}")

    # snapshot for multi-day formulas
    os.makedirs(HISTORY_DIR, exist_ok=True)
    keep = ("symbol", "nvdrNet", "nvdrPct", "shortVol", "shortPct", "shortOutVol", "shortOutPct", "close", "tags")
    with open(os.path.join(HISTORY_DIR, f"{data_date.isoformat()}.json"), "w", encoding="utf-8") as f:
        json.dump({"date": data_date.isoformat(), "formulaVersion": cfg.get("formulaVersion", "v1.0"), "stocks": [{k: s.get(k) for k in keep} for s in stocks]},
                  f, ensure_ascii=False)

    prev = load_json(DATA_PATH, {})
    already_sent = prev.get("alerted_date") == data_date.isoformat()
    force = os.environ.get("FORCE_ALERT", "").lower() in ("1", "true", "yes")

    payload = {
        "schemaVersion": SCHEMA_VERSION,
        "formulaVersion": cfg.get("formulaVersion", "v1.0"),
        "updated_at": f"{now_bkk.strftime('%d/%m')}/{now_bkk.year + 543} {now_bkk.strftime('%H:%M')}",
        "data_date": data_date.isoformat(),
        "data_date_th": thai_date_str(data_date),
        "basis": basis,
        "history_days": history_days,
        "counts": {"nvdr": int(len(nvdr_clean)), "short": int(len(short_clean)), "prices": len(prices)},
        "alerted_date": prev.get("alerted_date"),
        "stocks": stocks,
    }

    attach_live(payload, scan_syms)
    if NO_ALERT or (already_sent and not force):
        print("NO_ALERT set (evening run); skipping LINE" if NO_ALERT else f"LINE already sent for {data_date}; skipping (set FORCE_ALERT=1 to resend)")
    else:
        status = send_line_summary(lists, stocks, watch, basis, cfg, thai_date_str(data_date), history_days)
        if status == 200:
            payload["alerted_date"] = data_date.isoformat()

    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)


def main():
    owner = os.environ.get("LINE_OWNER_ID", "").strip()
    if os.environ.get("TEST_OWNER_ALERT", "").lower() in ("1", "true", "yes"):
        if not owner:
            raise SystemExit("LINE_OWNER_ID not set")
        status = line_push([{"type": "text", "text": "🔧 Ledger Obscura: ทดสอบช่องแจ้งเตือนเจ้าของ\nถ้าเห็นข้อความนี้ แปลว่าข้อความแจ้งระบบพังจะมาที่ LINE ส่วนตัวนี้ (ไม่เข้ากลุ่มลูกค้า)"}], to=owner)
        if status != 200:
            raise SystemExit(f"owner test push failed: {status}")
        return
    try:
        run_price_only() if PRICE_ONLY else run()
    except Exception as e:
        traceback.print_exc()
        mode = "รอบเที่ยง (ราคา)" if PRICE_ONLY else "รอบเย็น" if NO_ALERT else "รอบหลัก"
        # Failure alerts go to the owner's private LINE (LINE_OWNER_ID), never to customers.
        # Without LINE_OWNER_ID only the main run falls back to the customer target (old behaviour).
        if owner or not (NO_ALERT or PRICE_ONLY):
            try:
                line_push([{"type": "text", "text": f"❗ Ledger Obscura: {mode} ล้มเหลว\n{type(e).__name__}: {str(e)[:300]}\nข้อมูลบนเว็บยังเป็นชุดเดิม · ดู log ที่ GitHub Actions"}], to=owner or None)
            except Exception:
                pass
        raise


if __name__ == "__main__":
    main()
