"""Stage 1 - fetch: SET NVDR / Short Sales tables (Playwright) and Yahoo Finance prices.
Raw SET tables are saved untouched to data/raw/YYYY-MM-DD/."""
import datetime
import json
import os
import re

import pandas as pd

from .common import (BKK_TZ, NVDR_URL, RAW_DIR, SHORT_URL, is_valid_symbol, parse_num,
                     parse_thai_date, split_parts)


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

    if not best_rows:
        raise ValueError(f"Stock table rows not found on {url} (tables={n_tables})")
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
