"""Stage 6 - notify: LINE messages (customers via LINE_TARGET_ID, owner via LINE_OWNER_ID).
Any change to the text, timing or recipients is L4 (PROTOCOL.md): owner approval first,
and tests/expected_line_2026-12-14.txt must still match character for character."""
import os
import re

import requests

from .common import BUCKETS, DASHBOARD_URL, WATCHLIST_PATH, WATCHLIST_TXT, load_json
from .features import nvdr5_metric, nvdr_metric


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


def fmt_m(v, unit):
    if v is None:
        return "-"
    return f"{v:+,.0f}M{unit}" if abs(v) >= 10 else f"{v:+,.1f}M{unit}"


def fmt_dtc(s):
    d = s.get("daysToCover")
    return f"DTC {d:.1f}d" if d is not None else ""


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


def send_owner_test():
    owner = os.environ.get("LINE_OWNER_ID", "").strip()
    if not owner:
        raise SystemExit("LINE_OWNER_ID not set")
    status = line_push([{"type": "text", "text": "🔧 Ledger Obscura: ทดสอบช่องแจ้งเตือนเจ้าของ\nถ้าเห็นข้อความนี้ แปลว่าข้อความแจ้งระบบพังจะมาที่ LINE ส่วนตัวนี้ (ไม่เข้ากลุ่มลูกค้า)"}], to=owner)
    if status != 200:
        raise SystemExit(f"owner test push failed: {status}")


def send_failure_alert(e, mode, owner, customer_fallback):
    """Failure alerts go to the owner's private LINE (LINE_OWNER_ID), never to customers.
    Without LINE_OWNER_ID only the main run falls back to the customer target (old behaviour)."""
    if owner or customer_fallback:
        try:
            line_push([{"type": "text", "text": f"❗ Ledger Obscura: {mode} ล้มเหลว\n{type(e).__name__}: {str(e)[:300]}\nข้อมูลบนเว็บยังเป็นชุดเดิม · ดู log ที่ GitHub Actions"}], to=owner or None)
        except Exception:
            pass
