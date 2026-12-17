"""Phase 2C.3: fail-closed, read-only adapter for explicitly supported SET exports.

The original XLSX is never repaired or rewritten. Only its worksheet values,
headers and numeric-format codes are read; invalid decorative styles do not
prevent extraction. No network, scraping, scheduling, signals or publication.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .phase2a import BKK, FIELDS, SOURCE, THAI_MONTHS, iso_date, number, symbol, timestamp
from .forward import MANIFEST_VERSION, digest, immutable, json_bytes, private_path
from .warehouse import workspace

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "p": "http://schemas.openxmlformats.org/package/2006/relationships"}
MAX_XLSX = 20_000_000
MAX_XML = 20_000_000
MAX_ROWS = 20_000
MONTHS = {m: i for i, m in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
SHEETS = {"nvdr": "NVDR Trading by Stock", "short": "Short Sales"}
NVDR_COLS = dict(zip(FIELDS["nvdr"], "BCDEF"))
SHORT_COLS = {
    "local_short_shares": "B", "nvdr_short_shares": "C", "short_shares": "D",
    "short_value_baht": "E", "short_pct": "F", "local_outstanding_shares": "G",
    "nvdr_outstanding_shares": "H", "outstanding_shares": "I", "outstanding_pct": "J",
}
HEADERS = {
    "nvdr": {6: {"A": "Symbol", "B": "Volume (Share)", "G": "Value (Baht)"},
             7: dict(zip("BCDEFGHIJK", ("Buy", "Sell", "Total", "Net", "%*",
                                         "Buy", "Sell", "Total", "Net", "%*")))},
    "short": {
        12: {"A": "หลักทรัพย์", "B": "ปริมาณการขายชอร์ต (หุ้น)",
             "E": "มูลค่าการขายชอร์ต (บาท)", "F": "% มูลค่าการขายชอร์ตเทียบกับมูลค่าการซื้อขายรวม",
             "G": "ปริมาณการขายชอร์ตที่ยังไม่ได้ซื้อคืน ณ สิ้นวัน (หุ้น)",
             "J": "ปริมาณการขายชอร์ตที่ยังไม่ได้ซื้อคืนของหลักทรัพย์ทั้งหมด/จำนวนหุ้นชำระแล้ว (%)"},
        13: {"B": "Local", "C": "NVDR", "D": "ทั้งหมด", "G": "Local", "H": "NVDR", "I": "ทั้งหมด"},
    },
}


def bounded_xml(z, name):
    info = z.getinfo(name)
    if info.file_size > MAX_XML:
        raise ValueError("XLSX part exceeds private pilot size limit")
    data = z.read(info)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("unsupported XML declarations")
    return ET.fromstring(data)


def workbook_rows(payload, kind):
    if len(payload) > MAX_XLSX:
        raise ValueError("export exceeds private pilot size limit")
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError("duplicate ZIP entries")
        book = bounded_xml(z, "xl/workbook.xml")
        sheets = book.findall(".//m:sheet", NS)
        if len(sheets) != 1 or sheets[0].get("name") != SHEETS[kind]:
            raise ValueError("unexpected export sheet")
        rid = sheets[0].get("{" + NS["r"] + "}id")
        rels = bounded_xml(z, "xl/_rels/workbook.xml.rels")
        matches = [r for r in rels.findall("p:Relationship", NS)
                   if r.get("Id") == rid and r.get("Type", "").endswith("/worksheet")]
        if len(matches) != 1 or matches[0].get("TargetMode") == "External":
            raise ValueError("unexpected worksheet relationship")
        target = matches[0].get("Target")
        if target not in ("worksheets/sheet1.xml", "/xl/worksheets/sheet1.xml"):
            raise ValueError("unsupported worksheet layout")
        path = "xl/worksheets/sheet1.xml"

        shared = []
        if "xl/sharedStrings.xml" in names:
            root = bounded_xml(z, "xl/sharedStrings.xml")
            shared = ["".join(t.text or "" for t in x.findall(".//m:t", NS))
                      for x in root.findall("m:si", NS)]
        # Parse number formats structurally, never interpret decorative
        # colors/fonts. SET's current XLSX can contain invalid RGB values.
        styles = bounded_xml(z, "xl/styles.xml")
        formats = {x.get("numFmtId"): x.get("formatCode", "")
                   for x in styles.findall("m:numFmts/m:numFmt", NS)}
        xfs = styles.findall("m:cellXfs/m:xf", NS)

        def percent_style(c):
            k = int(c.get("s", "0"))
            if k < 0 or k >= len(xfs):
                raise ValueError("cell style index out of bounds")
            fmt = xfs[k].get("numFmtId", "0")
            # Official sample uses built-in percent format 10. Accept
            # conventional custom percent formats only, not escaped literals.
            return fmt in ("9", "10") or bool(re.fullmatch(
                r"[#,0.]+%", formats.get(fmt, "")))

        rows = {}
        root = bounded_xml(z, path)
        for row in root.findall(".//m:sheetData/m:row", NS):
            idx = int(row.get("r", "0"))
            if not 1 <= idx <= MAX_ROWS or idx in rows:
                raise ValueError("invalid/duplicate row")
            cells = {}
            for c in row.findall("m:c", NS):
                coord = re.fullmatch(r"([A-Z]{1,3})([1-9]\d*)", c.get("r", ""))
                if not coord or int(coord[2]) != idx or coord[1] in cells:
                    raise ValueError("invalid/duplicate cell")
                if c.find("m:f", NS) is not None:
                    raise ValueError("formula in source export")
                val = c.find("m:v", NS)
                val = val.text if val is not None else None
                typ = c.get("t", "n")
                if typ == "s" and val is not None:
                    j = int(val)
                    if not 0 <= j < len(shared):
                        raise ValueError("shared string index out of bounds")
                    val = shared[j]
                elif typ == "inlineStr":
                    val = "".join(t.text or "" for t in c.findall(".//m:t", NS))
                elif typ not in ("n", "s", "str"):
                    raise ValueError("unsupported cell type")
                cells[coord[1]] = (val, percent_style(c))
            rows[idx] = cells
        return rows


def field(rows, i, col):
    return rows.get(i, {}).get(col, (None, False))[0]


def normalized(text):
    return " ".join((text or "").split())


def english_date(value):
    m = re.fullmatch(r"As of (\d{1,2}) ([A-Za-z]{3}) (\d{4})", normalized(value))
    if not m or m[2] not in MONTHS:
        raise ValueError("missing/invalid NVDR As of report date")
    return date(int(m[3]), MONTHS[m[2]], int(m[1])).isoformat()


def thai_date(value, prefix):
    m = re.fullmatch(re.escape(prefix) + r" (\d{1,2}) (\S+) (25\d\d)", normalized(value))
    if not m or m[2] not in THAI_MONTHS:
        raise ValueError("missing/invalid Short/SI report date")
    return date(int(m[3]) - 543, THAI_MONTHS[m[2]], int(m[1])).isoformat()


def parse_set_export(payload, kind, report_date):
    """Return normalized values; require exact supported headers and date."""
    if kind not in SHEETS:
        raise ValueError("unsupported SET export kind")
    day = iso_date(report_date).isoformat()
    rows = workbook_rows(payload, kind)
    for i, columns in HEADERS[kind].items():
        for col, value in columns.items():
            if normalized(field(rows, i, col)) != value:
                raise ValueError(f"unexpected {kind} header {col}{i}")
    if kind == "nvdr":
        if english_date(field(rows, 4, "K")) != day:
            raise ValueError("NVDR As of date mismatch")
        start, columns, footer = 8, NVDR_COLS, "Remark"
    else:
        if thai_date(field(rows, 11, "F"), "ข้อมูลการขายชอร์ต วันที่") != day or thai_date(
                field(rows, 11, "J"), "ข้อมูลการขายชอร์ตที่ยังไม่ได้ซื้อคืน ณ วันที่") != day:
            raise ValueError("Short/SI report dates disagree")
        start, columns, footer = 14, SHORT_COLS, "หมายเหตุ"

    result, seen, ended = [], set(), False
    body_cols = set("ABCDEFGHIJK" if kind == "nvdr" else "ABCDEFGHIJ")
    for i, row in sorted(rows.items()):
        if i < start:
            continue
        name = normalized(field(rows, i, "A"))
        if name == footer:
            ended = True
            continue
        populated = any(normalized(v) for v, _ in row.values())
        if ended:
            # No hidden or misplaced data records below the remarks boundary.
            if name and re.fullmatch(r"[A-Z0-9&._-]{1,20}", name) and re.search("[A-Z]", name):
                raise ValueError("unexpected symbol below footer")
            continue
        if not populated:
            continue
        if not name or set(k for k, (v, _) in row.items() if normalized(v)) - body_cols:
            raise ValueError(f"invalid body layout at row {i}")
        sym = symbol(name)
        if sym in seen or sym != name:
            raise ValueError("duplicate/noncanonical symbol")
        seen.add(sym)
        values = {}
        for k, col in columns.items():
            raw, pct = row.get(col, (None, False))
            v = number(raw, k) if not (kind == "short" and k.endswith("_pct")) else None
            if kind == "short" and k.endswith("_pct"):
                if normalized(raw) not in ("", "-", "–", "—"):
                    if not pct:
                        raise ValueError("Short/SI percentage lacks fraction format")
                    # Preserve blank vs real zero; convert Excel fraction into
                    # percentage points for the existing Phase 2A contract.
                    try:
                        v = number(str(Decimal(raw) * 100), k)
                    except InvalidOperation as exc:
                        raise ValueError("invalid Short/SI percent") from exc
            elif k.endswith("_pct") and v is not None and pct:
                raise ValueError("NVDR percentage unexpectedly uses fraction format")
            values[k] = v
        # A measured identity failure is not missingness; reject it.
        if kind == "nvdr" and all(values[k] is not None for k in
                                  ("buy_shares", "sell_shares", "total_shares", "net_shares")):
            if values["buy_shares"] + values["sell_shares"] != values["total_shares"] or values["buy_shares"] - values["sell_shares"] != values["net_shares"]:
                raise ValueError("NVDR flow identity mismatch")
        result.append({"symbol": sym, **values})
    if not result or not ended:
        raise ValueError("empty table or missing source footer")
    return result


def prepare_set_capture(path, kind, report_date, observed_at, *, now=None):
    """Read original once; validate its report date and preserve retrieval time."""
    path = Path(path)
    if not path.is_file() or path.is_symlink() or path.suffix.lower() != ".xlsx":
        raise ValueError("original XLSX missing or symlinked")
    if path.stat().st_size > MAX_XLSX:
        raise ValueError("export exceeds private pilot size limit")
    # Reject cross-platform path syntax in original name.
    if any(c in path.name for c in ("/", "\\", ":")):
        raise ValueError("invalid original filename")
    day = iso_date(report_date).isoformat()
    observed = timestamp(observed_at)
    now = timestamp(now or datetime.now(timezone.utc).isoformat())
    if observed > now or datetime.fromisoformat(observed).astimezone(BKK).date().isoformat() < day:
        raise ValueError("invalid retrieval timestamp for report date")
    payload = path.read_bytes()
    rows = parse_set_export(payload, kind, day)
    return {"kind": kind, "report_date": day, "observed_at": observed,
            "source_url": SOURCE[kind], "original_name": path.name,
            "original_sha256": hashlib.sha256(payload).hexdigest(), "payload": payload, "rows": rows}


def persist_set_capture(root, prepared, *, attest_rights=False):
    """Write private original, Phase 2A canonical import and manifest.

    The manifest attests the report header verified by this specific parser;
    first-publication timing and authorization for redistribution are NOT asserted.
    """
    if not attest_rights:
        raise ValueError("confirm permission for private retention/use before capture")
    root = Path(root).resolve()
    kind = prepared["kind"]
    day = prepared["report_date"]
    obs = prepared["observed_at"]
    sha = prepared["original_sha256"]
    original = prepared["payload"]
    if digest(original) != sha:
        raise ValueError("original bytes changed")
    fields = ["kind", "trade_date", "symbol", "observed_at", "source_url", "date_evidence",
              "original_sha256", "original_name", *FIELDS[kind]]
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for r in prepared["rows"]:
        writer.writerow({"kind": kind, "trade_date": day, "observed_at": obs,
                         "source_url": prepared["source_url"], "date_evidence": "export_attested",
                         "original_sha256": sha, "original_name": prepared["original_name"], **r})
    canonical = buf.getvalue().encode("utf-8")
    work = workspace(root)
    forward = private_path(work, "forward")
    original_path = private_path(forward, "originals", sha, prepared["original_name"])
    import_path = private_path(work, "imports", f"set-{kind}-{digest(canonical)[:24]}.csv")
    manifest = {
        "schema_version": MANIFEST_VERSION, "kind": kind, "report_date": day,
        "observed_at": obs, "source_url": prepared["source_url"], "date_attested": True,
        "private_rights_attested": True, "first_publication_verified": False,
        "parser": "set_ooxml_v1", "original_path": original_path.relative_to(work).as_posix(),
        "original_sha256": sha, "import_path": import_path.relative_to(work).as_posix(),
        "import_sha256": digest(canonical), "rows": len(prepared["rows"]),
        "mappings": NVDR_COLS if kind == "nvdr" else SHORT_COLS,
    }
    payload = json_bytes(manifest)
    cap = digest(payload)
    manifest_path = private_path(forward, "captures", cap + ".json")
    immutable(original_path, original)
    immutable(import_path, canonical)
    immutable(manifest_path, payload)
    return cap, len(prepared["rows"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file")
    p.add_argument("--root", default=".")
    p.add_argument("--kind", choices=list(SHEETS), required=True)
    p.add_argument("--report-date", required=True)
    p.add_argument("--observed-at", required=True)
    p.add_argument("--apply", action="store_true", help="store private original/import/manifest")
    p.add_argument("--attest-rights", action="store_true")
    a = p.parse_args(argv)
    try:
        prepared = prepare_set_capture(a.file, a.kind, a.report_date, a.observed_at)
        result = {k: prepared[k] for k in ("kind", "report_date", "observed_at", "source_url", "original_sha256")}
        result.update(rows=len(prepared["rows"]), backtest_ready=False)
        if a.apply:
            result["capture_id"], _ = persist_set_capture(a.root, prepared, attest_rights=a.attest_rights)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, OSError, TypeError, IndexError, zipfile.BadZipFile, ET.ParseError) as exc:
        p.exit(2, f"SET export error: {exc}\n")


if __name__ == "__main__":
    main()
