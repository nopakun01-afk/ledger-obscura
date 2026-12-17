"""Offline, provenance-preserving Phase 2A audit and backfill staging.

No network calls, production writes or signals. Input CSVs are explicitly
mapped exports, not an assumed SET export format.
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

BKK = timezone(timedelta(hours=7))
THAI_MONTHS = dict(zip(
    ("ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."),
    range(1, 13)))
FIELDS = {
    "nvdr": ("buy_shares", "sell_shares", "total_shares", "net_shares", "nvdr_pct"),
    "short": ("local_short_shares", "nvdr_short_shares", "short_shares", "short_value_baht",
              "short_pct", "local_outstanding_shares", "nvdr_outstanding_shares",
              "outstanding_shares", "outstanding_pct"),
    "price": ("open", "high", "low", "close", "volume", "adjusted_close"),
    "legacy_price": ("close",),
}
META = ("kind", "trade_date", "symbol", "observed_at", "source_url", "date_evidence",
        "input_path", "input_sha256", "original_sha256", "original_name", "version")
ALL_METRICS = tuple(dict.fromkeys(k for fields in FIELDS.values() for k in fields))
CORE = {"nvdr": ("net_shares",), "short": ("short_shares", "outstanding_shares"),
        "price": ("open", "close", "volume"), "legacy_price": ("close",)}
SOURCE = {
    "nvdr": "https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock",
    "short": "https://www.set.or.th/th/market/statistics/short-sales/total-short-sales",
}
BAD_SYMBOLS = {"NVDR", "LOCAL", "TOTAL", "BUY", "SELL", "NET", "SYMBOL", "NAN", "NONE"}
TRUSTED_DATE_EVIDENCE = {"header_confirmed", "export_attested"}


def iso_date(value):
    d = date.fromisoformat(str(value))
    if d.isoformat() != value:
        raise ValueError(f"non-ISO date: {value}")
    return d


def timestamp(value):
    if not value:
        raise ValueError("observed_at missing")
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("observed_at has no timezone")
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


def number(value, field):
    s = str(value if value is not None else "").strip().replace(",", "").removesuffix("%")
    if s in ("", "-", "–", "—"):
        return None  # missing is NOT a measured zero
    try:
        n = Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"{field}: invalid number {value!r}") from exc
    if not n.is_finite() or (field != "net_shares" and n < 0):
        raise ValueError(f"{field}: invalid sign/non-finite: {value!r}")
    if field.endswith("_pct") and n > 100:
        raise ValueError(f"{field}: percentage exceeds 100")
    if field.endswith("_shares") or field == "volume":
        if n != n.to_integral_value():
            raise ValueError(f"{field}: fractional shares")
        return int(n)
    return str(n)


def symbol(value):
    s = str(value).splitlines()[0].strip().upper()
    if s in BAD_SYMBOLS or not re.fullmatch(r"[A-Z0-9&._-]{1,20}", s) or not re.search("[A-Z]", s):
        raise ValueError(f"invalid symbol: {s!r}")
    return s


def header_dates(header):
    found = set()
    for d, m, y in re.findall(r"(\d{1,2})\s*([ก-๙]{1,3}\.[ก-๙]{1,2}\.)\s*(25\d\d)", header):
        if m in THAI_MONTHS:
            found.add(date(int(y)-543, THAI_MONTHS[m], int(d)))
    for raw in re.findall(r"(?<!\d)20\d{2}-\d{2}-\d{2}(?!\d)", header):
        found.add(iso_date(raw))
    return found


def content_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def make_row(kind, day, sym, observed, source, evidence, path, digest, values):
    if observed and datetime.fromisoformat(observed).astimezone(BKK).date() < day:
        raise ValueError("observed_at precedes trade_date")
    row = dict(kind=kind, trade_date=day.isoformat(), symbol=symbol(sym),
               observed_at=observed, source_url=source, date_evidence=evidence,
               input_path=path, input_sha256=digest, version="1")
    row.update({key: number(values.get(key), key) for key in FIELDS[kind]})
    return row


def raw_records(path, root):
    kind = path.stem.removeprefix("set_")
    if kind not in SOURCE:
        raise ValueError("unknown raw SET kind")
    day = iso_date(path.parent.name)
    data = read_json(path)
    if data.get("source") != SOURCE[kind]:
        raise ValueError("unexpected source URL")
    observed = timestamp(data.get("fetched_at"))
    header = data.get("header_text", "")
    dates = header_dates(header)
    if dates and dates != {day}:
        raise ValueError(f"header dates disagree with folder: {sorted(dates)}")
    evidence = "header_confirmed" if dates else "folder_only"
    rows = data.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty raw rows")
    count_match = re.search(r"จาก\s*([\d,]+)\s*รายการ|of\s*([\d,]+)", header)
    if count_match and len(rows) != int((count_match.group(1) or count_match.group(2)).replace(",", "")):
        raise ValueError("pagination row count mismatch")
    result = []
    digest = content_hash(path)
    rel = path.relative_to(root).as_posix()
    for row in rows:
        if kind == "nvdr":
            if len(row) != 3 or len(row[1].split()) != 4:
                raise ValueError("unexpected NVDR table layout")
            values = dict(zip(FIELDS[kind], [*row[1].split(), row[2]]))
        else:
            if len(row) != 6 or len(row[1].split()) != 3 or len(row[4].split()) != 3:
                raise ValueError("unexpected short table layout")
            values = dict(zip(FIELDS[kind], [*row[1].split(), row[2], row[3],
                                             *row[4].split(), row[5]]))
        result.append(make_row(kind, day, row[0], observed, data["source"], evidence, rel, digest, values))
    check_unique_symbols(result)
    return result


def check_unique_symbols(rows):
    keys = [(r["kind"], r["trade_date"], r["symbol"], r["observed_at"]) for r in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate symbol/date/vintage")


def legacy_records(path, root):
    data = read_json(path)
    day = iso_date(data["date"])
    if path.stem != day.isoformat():
        raise ValueError("history date mismatch")
    digest = content_hash(path)
    rows = [make_row("legacy_price", day, r["symbol"], None, "history snapshot",
                     "snapshot_only", path.relative_to(root).as_posix(), digest,
                     {"close": r.get("close")})
            for r in data["stocks"]]
    check_unique_symbols(rows)
    return rows


def import_records(path, root):
    # Canonical CSV: caller maps verified original export headings and attests
    # report date; we do not pretend to have verified the underlying Excel.
    result = []
    digest = content_hash(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"kind", "trade_date", "symbol", "observed_at", "source_url", "date_evidence"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("missing canonical import metadata columns")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("duplicate CSV columns")
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("malformed CSV row")
            kind = row["kind"]
            if kind not in ("nvdr", "short", "price"):
                raise ValueError("invalid import kind")
            if row["date_evidence"] != "export_attested":
                raise ValueError("imports require export_attested")
            if not row["source_url"].startswith("https://"):
                raise ValueError("source_url must be HTTPS")
            if not set(CORE[kind]).issubset(reader.fieldnames):
                raise ValueError(f"missing core columns for {kind}")
            record = make_row(kind, iso_date(row["trade_date"]), row["symbol"],
                              timestamp(row["observed_at"]), row["source_url"],
                              "export_attested", path.relative_to(root).as_posix(), digest, row)
            if not re.fullmatch(r"[0-9a-f]{64}", row.get("original_sha256", "")) or not row.get("original_name"):
                raise ValueError("original export provenance missing")
            record.update(original_sha256=row["original_sha256"], original_name=row["original_name"])
            result.append(record)
    if not result:
        raise ValueError("empty CSV")
    check_unique_symbols(result)
    return result


def collect(root):
    observations, errors = [], []
    inputs = [(p, raw_records) for p in sorted((root/"data/raw").glob("*/set_*.json"))]
    inputs += [(p, legacy_records) for p in sorted((root/"history").glob("*.json"))]
    inputs += [(p, import_records) for p in sorted((root/"quantlab_work/imports").glob("*.csv"))]
    archive = root/"quantlab_work/archive"
    inputs += [(p, raw_records) for p in sorted(archive.glob("*/data/raw/*/set_*.json"))]
    inputs += [(p, import_records) for p in sorted(archive.glob("*/quantlab_work/imports/*.csv"))]
    for path, reader in inputs:
        try:
            if archive in path.parents:
                digest = path.relative_to(archive).parts[0]
                if path.resolve() != path or content_hash(path) != digest:
                    raise ValueError("archive content checksum/path mismatch")
            observations.extend(reader(path, root))
        except (ValueError, KeyError, TypeError, IndexError, OSError, InvalidOperation) as exc:
            errors.append({"path": path.relative_to(root).as_posix(), "error": str(exc)})
    # Same vintage from multiple files is ambiguous. Preserve originals;
    # flag and exclude conflicting rows instead of selecting arbitrarily.
    by_key = defaultdict(list)
    for row in observations:
        key = tuple(row[k] for k in ("kind", "trade_date", "symbol", "observed_at"))
        by_key[key].append(row)
    output = []
    for key, rows in sorted(by_key.items(), key=lambda kv: str(kv[0])):
        if len(rows) > 1:
            comparable = {tuple(str(r.get(f)) for f in (*FIELDS[key[0]], "source_url", "date_evidence")) for r in rows}
            if len(comparable) > 1:
                errors.append({"key": key, "error": "conflicting observations at identical vintage"})
                continue
        output.append(rows[0])
    return output, errors, len(inputs)


def coverage(rows):
    # Do not count different vintages as extra symbols or trade dates.
    groups = defaultdict(list)
    for row in rows:
        groups[(row["trade_date"], row["kind"])].append(row)
    report = []
    for (day, kind), group in sorted(groups.items()):
        valid = {r["symbol"] for r in group if r["date_evidence"] in TRUSTED_DATE_EVIDENCE
                 and all(r.get(k) is not None for k in CORE[kind])}
        report.append({"trade_date": day, "kind": kind, "symbols": len({r["symbol"] for r in group}),
                       "observations": len(group), "date_evidence_symbols": len({r["symbol"] for r in group if r["date_evidence"] in TRUSTED_DATE_EVIDENCE}),
                       "date_and_core_complete_symbols": len(valid),
                       "date_evidence": "|".join(sorted({r["date_evidence"] for r in group}))})
    return report


def calendar_audit(root, rows):
    """Expected sessions supplied from an official/verified trading calendar.

    Do not infer holidays from weekdays or detect available data as the calendar.
    """
    path = root/"quantlab_work/calendar.csv"
    if not path.exists():
        return {"status": "missing_calendar", "expected_sessions": None}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or "trade_date" not in reader.fieldnames:
            raise ValueError("calendar.csv requires trade_date")
        expected = [iso_date(r["trade_date"]).isoformat() for r in reader]
    if not expected or len(set(expected))!=len(expected):
        raise ValueError("calendar contains no sessions or duplicates")
    expected=sorted(expected)
    per_kind={}
    for kind in ("nvdr","short","price"):
        evidence = {r["trade_date"] for r in rows if r["kind"]==kind and r["date_evidence"] in TRUSTED_DATE_EVIDENCE}
        per_kind[kind] = {"days_with_date_evidence":len(set(expected)&evidence),
                          "missing_days":sorted(set(expected)-evidence)}
    return {"status":"user_supplied_calendar", "calendar_sha256":content_hash(path),
            "first_session":expected[0],"last_session":expected[-1],"expected_sessions":len(expected),
            "per_kind":per_kind}


def make_report(rows, errors, inputs):
    cov = coverage(rows)
    dates = sorted({r["trade_date"] for r in rows})
    counts = Counter(r["kind"] for r in rows)
    dated = {kind: sorted({r["trade_date"] for r in rows if r["kind"] == kind and r["date_evidence"] in TRUSTED_DATE_EVIDENCE})
             for kind in ("nvdr", "short", "price")}
    return {"schema_version": 1, "inputs": inputs, "observations": len(rows),
            "counts_by_kind": dict(counts), "first_date": dates[0] if dates else None,
            "last_date": dates[-1] if dates else None,
            "source_dates_with_evidence": dated,
            "calendar_span_days": (date.fromisoformat(dates[-1])-date.fromisoformat(dates[0])).days+1 if dates else 0,
            "backtest_ready": False,
            "backtest_blockers": ["Six months of point-in-time data, exchange trading calendar and complete price/flow coverage not certified.",
                                  "An observed_at timestamp is retrieval time, not original publication time; historical downloads are revised/as-retrieved evidence."],
            "coverage": cov, "errors": errors}


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Ledger Obscura repository root")
    parser.add_argument("--audit-only", action="store_true", help="print summary, write nothing")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    rows, errors, count = collect(root)
    report = make_report(rows, errors, count)
    try:
        report["calendar"] = calendar_audit(root, rows)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        errors.append({"path":"quantlab_work/calendar.csv","error":str(exc)})
        report["calendar"] = {"status":"invalid_calendar"}
    if not args.audit_only:
        out = root/"quantlab_work"
        if out.resolve() != out:
            parser.error("quantlab_work may not be a symlink")
        out.mkdir(exist_ok=True)
        # Write only isolated staging outputs, never production paths.
        for name in ("observations.csv", "coverage.csv", "audit.json"):
            if (out/name).is_symlink():
                parser.error(f"refusing symlink: {name}")
        write_csv(out/"observations.csv", rows, (*META,*ALL_METRICS))
        write_csv(out/"coverage.csv", report["coverage"], ("trade_date", "kind", "symbols", "observations",
                  "date_evidence_symbols", "date_and_core_complete_symbols", "date_evidence"))
        (out/"audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if errors or not rows else 0


if __name__ == "__main__":
    raise SystemExit(main())
