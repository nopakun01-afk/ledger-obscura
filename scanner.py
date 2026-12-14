import datetime
import json
import os
import re
import pandas as pd
import requests
from playwright.sync_api import sync_playwright

NVDR_URL = "https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock"
SHORT_URL = "https://www.set.or.th/th/market/statistics/short-sales/total-short-sales"
DASHBOARD_URL = "https://nopakun01-afk.github.io/ledger-obscura/"

BAD_SYMBOLS = {"NVDR", "LOCAL", "TOTAL", "BUY", "SELL", "NET", "SYMBOL", "NAN", "NONE"}


def is_valid_symbol(val):
    s = str(val).strip()
    if not s or s.upper() in BAD_SYMBOLS:
        return False
    return bool(re.match(r"^[A-Za-z0-9&._-]{1,15}$", s) and re.search(r"[A-Za-z]", s))


def parse_num(val):
    s = str(val).replace(",", "").replace("%", "").strip()
    if s in ("", "-", "nan", "None"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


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

    for label in ("All", "ทั้งหมด"):
        try:
            btn = page.get_by_text(label, exact=True).first
            if btn.is_visible(timeout=2000):
                btn.click(timeout=3000)
                page.wait_for_timeout(2000)
                break
        except Exception:
            pass

    tables = page.evaluate(
        """() => Array.from(document.querySelectorAll('table')).map(tbl =>
            Array.from(tbl.querySelectorAll('tbody tr')).map(tr =>
                Array.from(tr.querySelectorAll('td')).map(td => td.innerText.trim())
            ).filter(r => r.length >= 3)
        )"""
    )

    best_rows = []
    best_score = 0
    for rows in tables:
        score = sum(1 for r in rows if is_valid_symbol(r[0].splitlines()[0]))
        if score > best_score:
            best_score = score
            best_rows = rows

    if not best_rows:
        raise ValueError(f"Stock table rows not found on {url} (tables={len(tables)})")
    return best_rows


def parse_nvdr_rows(rows):
    records = []
    for r in rows:
        sym = r[0].splitlines()[0].strip()
        if not is_valid_symbol(sym):
            continue
        # Flatten any multiline numbers inside cells after symbol
        nums = []
        for cell in r[1:]:
            for part in re.split(r"[\s\n]+", cell.strip()):
                if part:
                    nums.append(part)
        # SET NVDR order: BuyVol, SellVol, TotalVol, NetVol, BuyVal, SellVal, TotalVal, NetVal, %Total
        net_vol = parse_num(nums[3]) if len(nums) >= 4 else parse_num(r[-1])
        pct_val = parse_num(nums[8]) if len(nums) >= 9 else (parse_num(nums[-1]) if len(nums) >= 5 else 0.0)
        records.append({
            "symbol": sym,
            "nvdrNet": int(round(net_vol)),
            "nvdrPct": round(pct_val, 2),
        })
    df = pd.DataFrame(records).drop_duplicates(subset=["symbol"])
    return df


def parse_short_rows(rows):
    records = []
    for r in rows:
        sym = r[0].splitlines()[0].strip()
        if not is_valid_symbol(sym):
            continue
        # Short Volume cell may contain Local / NVDR / Total lines -> take last numeric value
        vol_parts = [p for p in re.split(r"[\s\n]+", r[1].strip()) if p]
        short_vol = parse_num(vol_parts[-1]) if vol_parts else 0.0

        # Find % Short in remaining cells (prefer cell containing '%' or index 3)
        short_pct = 0.0
        for cell in r[2:5]:
            if "%" in cell or re.match(r"^\d+(\.\d+)?$", cell.strip()):
                # On SET Short Sales: r[2] is Value (Baht), r[3] is % Short
                pass
        if len(r) >= 4:
            pct_parts = [p for p in re.split(r"[\s\n]+", r[3].strip()) if p]
            short_pct = parse_num(pct_parts[-1]) if pct_parts else 0.0
        elif len(r) == 3:
            pct_parts = [p for p in re.split(r"[\s\n]+", r[2].strip()) if p]
            short_pct = parse_num(pct_parts[-1]) if pct_parts else 0.0

        records.append({
            "symbol": sym,
            "shortVol": int(round(short_vol)),
            "shortPct": round(short_pct, 2),
        })
    df = pd.DataFrame(records).drop_duplicates(subset=["symbol"])
    return df


def fetch_set_tables():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        try:
            context = browser.new_context(
                locale="th-TH",
                viewport={"width": 1440, "height": 900},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            )
            page = context.new_page()
            nvdr_rows = extract_table_rows(page, NVDR_URL, min_tables=1)
            short_rows = extract_table_rows(page, SHORT_URL, min_tables=2)
            print("NVDR sample row:", nvdr_rows[0] if nvdr_rows else None)
            print("Short sample row:", short_rows[0] if short_rows else None)
        finally:
            browser.close()
    return parse_nvdr_rows(nvdr_rows), parse_short_rows(short_rows)


def send_line_summary(merged, updated_str):
    token = os.environ.get("LINE_CHANNEL_TOKEN", "").strip()
    target_id = os.environ.get("LINE_TARGET_ID", "").strip()
    if not token or not target_id:
        print("LINE secrets not set; skipping LINE notification.")
        return

    rebound = (
        merged[(merged["shortPct"] >= 5.0) & (merged["nvdrNet"] > 500000)]
        .sort_values("nvdrNet", ascending=False)["symbol"]
        .head(5)
        .tolist()
    )
    accum = (
        merged[(merged["nvdrNet"] > 1000000) & (merged["shortPct"] < 5.0)]
        .sort_values("nvdrNet", ascending=False)["symbol"]
        .head(5)
        .tolist()
    )
    danger = (
        merged[(merged["nvdrNet"] < -1000000) & (merged["shortPct"] >= 8.0)]
        .sort_values("nvdrNet", ascending=True)["symbol"]
        .head(5)
        .tolist()
    )

    msg = (
        f"📊 Ledger Obscura SET Scan ({updated_str})\n"
        f"🚀 Rebound: {', '.join(rebound) or '-'}\n"
        f"💎 Smart Money: {', '.join(accum) or '-'}\n"
        f"⚠️ Distribution: {', '.join(danger) or '-'}\n"
        f"🔗 ดูทั้งหมด: {DASHBOARD_URL}"
    )
    resp = requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"to": target_id, "messages": [{"type": "text", "text": msg}]},
        timeout=15,
    )
    print("LINE API status:", resp.status_code)


def main():
    nvdr_clean, short_clean = fetch_set_tables()
    merged = pd.merge(nvdr_clean, short_clean, on="symbol", how="outer").fillna(0)
    for col in ("nvdrNet", "shortVol"):
        merged[col] = merged[col].astype(int)
    for col in ("nvdrPct", "shortPct"):
        merged[col] = merged[col].astype(float).round(2)

    print(f"Merged {len(merged)} symbols; sample: {merged['symbol'].head(5).tolist()}")

    bkk_tz = datetime.timezone(datetime.timedelta(hours=7))
    now_bkk = datetime.datetime.now(bkk_tz)
    thai_year = now_bkk.year + 543
    updated_str = f"{now_bkk.strftime('%d/%m')}/{thai_year} {now_bkk.strftime('%H:%M')}"

    payload = {"updated_at": updated_str, "stocks": merged.to_dict(orient="records")}
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    send_line_summary(merged, updated_str)


if __name__ == "__main__":
    main()