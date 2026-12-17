"""Stage an authorized CSV/XLSX export with explicit column mappings.

No assumptions about vendor workbook layout. Original file is never edited.
Use actual retrieval timestamp; never backdate it to the historical trade date.
"""
import argparse
import csv
import json
from datetime import date, datetime
from pathlib import Path

from .phase2a import FIELDS, CORE, content_hash, iso_date, timestamp, number, symbol


def read_table(path, sheet=None, header_row=1):
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.reader(f))[header_row-1:]
    if path.suffix.lower() == ".xlsx":
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise ValueError("XLSX: install openpyxl or save the sheet as UTF-8 CSV") from exc
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            ws = wb[sheet] if sheet else wb.active
            return list(ws.iter_rows(min_row=header_row, values_only=True))
        finally:
            wb.close()
    raise ValueError("choose CSV or XLSX")


def cell_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return iso_date(str(value).strip())


def stage(path, root, kind, source, observed_at, trade_date, date_column, mappings, sheet=None, header_row=1):
    if kind not in ("nvdr", "short", "price"):
        raise ValueError("invalid kind")
    if not source.startswith("https://"):
        raise ValueError("source must be the authorized HTTPS export page")
    observed = timestamp(observed_at)
    rows = read_table(path, sheet, header_row)
    if not rows:
        raise ValueError("empty table")
    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    used = {"symbol", *CORE[kind]}
    if not used.issubset(mappings):
        raise ValueError(f"missing required mappings: {sorted(used-set(mappings))}")
    if set(mappings)-{"symbol", *FIELDS[kind]}:
        raise ValueError("unknown canonical field mapping")
    for heading in [*mappings.values(), *([date_column] if date_column else [])]:
        if headers.count(heading) != 1:
            raise ValueError(f"export heading not uniquely found: {heading!r}")
    if bool(trade_date) == bool(date_column):
        raise ValueError("provide exactly one of trade_date or date_column")
    original_hash = content_hash(path)
    seen = set()
    normalized = []
    from .phase2a import BKK
    for line, cells in enumerate(rows[1:], header_row+1):
        if all(v is None or str(v).strip()=="" for v in cells):
            continue
        data = dict(zip(headers, cells))
        sym = symbol(data[mappings["symbol"]])
        day = iso_date(trade_date) if trade_date else cell_date(data[date_column])
        if day > datetime.fromisoformat(observed).astimezone(BKK).date():
            raise ValueError(f"line {line}: trade_date after retrieval")
        if (day, sym) in seen:
            raise ValueError(f"line {line}: duplicate symbol/date")
        seen.add((day, sym))
        row = dict(kind=kind, trade_date=day.isoformat(), symbol=sym, observed_at=observed,
                   source_url=source, date_evidence="export_attested",
                   original_sha256=original_hash, original_name=path.name)
        for field in FIELDS[kind]:
            row[field] = number(data[mappings[field]], field) if field in mappings else None
        normalized.append(row)
    if not normalized:
        raise ValueError("empty normalized data")
    out = root/"quantlab_work"/"imports"
    if out.resolve() != out:
        raise ValueError("refusing symlinked staging directory")
    out.mkdir(parents=True, exist_ok=True)
    import hashlib
    key = hashlib.sha256(json.dumps(normalized,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
    target = out/f"{kind}-{key}.csv"
    if target.is_symlink():
        raise ValueError("refusing symlink")
    cols = ["kind","trade_date","symbol","observed_at","source_url","date_evidence","original_sha256","original_name", *FIELDS[kind]]
    # Idempotent; never overwrite an existing different file.
    import io
    body = io.StringIO(newline="")
    writer = csv.DictWriter(body, fieldnames=cols)
    writer.writeheader()
    writer.writerows(normalized)
    payload = body.getvalue().encode("utf-8")
    if target.exists():
        if target.read_bytes() != payload:
            raise ValueError("staging filename collision")
    else:
        target.write_bytes(payload)
    return target, len(normalized)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file")
    p.add_argument("--root",default=".")
    p.add_argument("--kind",choices=["nvdr","short","price"],required=True)
    p.add_argument("--source",required=True)
    p.add_argument("--observed-at",required=True,help="actual retrieval timestamp with timezone")
    d=p.add_mutually_exclusive_group(required=True)
    d.add_argument("--trade-date",help="ISO date attested from report header")
    d.add_argument("--date-column",help="column containing ISO dates or Excel date cells")
    p.add_argument("--field",action="append",required=True,metavar="CANONICAL=EXPORT_HEADER")
    p.add_argument("--sheet")
    p.add_argument("--header-row",type=int,default=1)
    p.add_argument("--attest",action="store_true",required=True,
                   help="I checked report dates and have rights to use the export for research")
    a=p.parse_args(argv)
    try:
        if a.header_row<1:
            raise ValueError("header-row must be positive")
        mappings={}
        for raw in a.field:
            k,v=raw.split("=",1)
            if k in mappings:
                raise ValueError(f"duplicate field {k}")
            mappings[k]=v
        out,count=stage(Path(a.file).resolve(),Path(a.root).resolve(),a.kind,a.source,a.observed_at,
                        a.trade_date,a.date_column,mappings,a.sheet,a.header_row)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        p.error(str(exc))
    print(f"Staged {count} rows: {out}")


if __name__ == "__main__":
    main()
