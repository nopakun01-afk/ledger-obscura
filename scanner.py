import datetime
import io
import json
import os
import pandas as pd
import requests
from playwright.sync_api import sync_playwright

NVDR_URL = "https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock"
SHORT_URL = "https://www.set.or.th/th/market/statistics/short-sales/total-short-sales"
DASHBOARD_URL = "https://nopakun01-afk.github.io/ledger-obscura/"


def flatten_columns(df):
    if isinstance(df.columns, pd.MultiIndex):
        raw_cols = [
            " ".join(dict.fromkeys(str(l).strip() for l in col if "Unnamed" not in str(l)))
            for col in df.columns
        ]
    else:
        raw_cols = [str(c).strip() for c in df.columns]

    seen = {}
    unique_cols = []
    for c in raw_cols:
        name = c or "col"
        if name in seen:
            seen[name] += 1
            unique_cols.append(f"{name} ({seen[name]})")
        else:
            seen[name] = 1
            unique_cols.append(name)
    df.columns = unique_cols
    return df


def is_symbol_series(s):
    vals = s.dropna().astype(str).str.strip()
    vals = vals[(vals != "") & (vals != "-") & (vals.str.lower() != "nan")]
    if vals.empty:
        return False
    return (
        vals.str.contains(r"^[A-Za-z0-9&._-]{1,20}$", regex=True).mean() >= 0.4
        and vals.str.contains(r"[A-Za-z]", regex=True).mean() >= 0.4
    )


def find_symbol_col(df):
    bad_words = ("ปริมาณ", "มูลค่า", "Volume", "Value", "ซื้อ", "ขาย", "สุทธิ", "Buy", "Sell", "Net", "%")
    for c in df.columns:
        if ("Symbol" in c or "หลักทรัพย์" in c) and not any(w in c for w in bad_words):
            if is_symbol_series(df[c]):
                return c
    for c in df.columns:
        if is_symbol_series(df[c]):
            return c
    return None


def find_stock_table(html):
    tables = pd.read_html(io.StringIO(html))
    candidates = []
    for idx, tbl in enumerate(tables):
        tbl = flatten_columns(tbl)
        sym_col = find_symbol_col(tbl)
        if len(tbl) >= 5 and sym_col is not None:
            candidates.append((tbl, sym_col))
    if candidates:
        return max(candidates, key=lambda item: len(item[0]))
    for idx, tbl in enumerate(tables):
        tbl = flatten_columns(tbl)
        print(f"Table {idx} shape={tbl.shape} cols={list(tbl.columns)}")
        print(tbl.head(2))
    raise ValueError(f"Stock table not found among {len(tables)} tables")


def to_number(series):
    cleaned = (
        series.astype(str)
        .str.replace(",", "", regex=False)
        .str.replace("%", "", regex=False)
        .str.strip()
        .replace({"-": "0", "": "0", "nan": "0"})
    )
    return pd.to_numeric(cleaned, errors="coerce").fillna(0)


def load_set_page(page, url, min_tables=1):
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
                page.wait_for_timeout(1500)
                break
        except Exception:
            pass
    return find_stock_table(page.content())


def fetch_set_tables():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        try:
            context = browser.new_context(
                locale="th-TH",
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            )
            page = context.new_page()
            df_nvdr, sym_n = load_set_page(page, NVDR_URL, min_tables=1)
            df_short, sym_s = load_set_page(page, SHORT_URL, min_tables=2)
        finally:
            browser.close()
    return df_nvdr, sym_n, df_short, sym_s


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
    df_nvdr, sym_n, df_short, sym_s = fetch_set_tables()
    print("NVDR columns:", list(df_nvdr.columns), "sym:", sym_n)
    print("Short columns:", list(df_short.columns), "sym:", sym_s)

    net_cands = [c for c in df_nvdr.columns if "Net" in c or "สุทธิ" in c]
    net_n = next((c for c in net_cands if "ปริมาณ" in c or "Volume" in c or "หุ้น" in c or "Shares" in c), net_cands[0])
    pct_n = next((c for c in df_nvdr.columns if "%" in c), None)

    nvdr_clean = pd.DataFrame({
        "symbol": df_nvdr[sym_n].astype(str).str.strip(),
        "nvdrNet": to_number(df_nvdr[net_n]).astype(int),
        "nvdrPct": to_number(df_nvdr[pct_n]).round(2) if pct_n else 0.0,
    })

    vol_cands = [
        c for c in df_short.columns
        if ("ปริมาณ" in c or "Volume" in c)
        and "%" not in c
        and "มูลค่า" not in c
        and "Value" not in c
        and "ยังไม่ได้ซื้อคืน" not in c
        and "Outstanding" not in c
    ]
    vol_s = next((c for c in vol_cands if "ทั้งหมด" in c or "Total" in c), vol_cands[0] if vol_cands else df_short.columns[1])
    pct_s = next(c for c in df_short.columns if "%" in c)

    short_clean = pd.DataFrame({
        "symbol": df_short[sym_s].astype(str).str.strip(),
        "shortVol": to_number(df_short[vol_s]).astype(int),
        "shortPct": to_number(df_short[pct_s]).round(2),
    })

    merged = pd.merge(nvdr_clean, short_clean, on="symbol", how="outer").fillna(0)
    merged = merged[~merged["symbol"].str.contains("รวม|Total|nan", case=False, na=False)]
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