"""Phase 2C.2: manual, licensed forward capture and private readiness audit.

No network, scheduling, production writes, signals, or data publication.
The report is diagnostic, never a certificate of backtest readiness.
"""
import argparse
import csv
import hashlib
import json
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from .phase2a import BKK, TRUSTED_DATE_EVIDENCE, collect, import_records, iso_date, timestamp
from .stage_export import stage
from .warehouse import workspace, write_atomic

KINDS = ("nvdr", "short", "price")
FULL = {"nvdr": ("buy_shares", "sell_shares", "total_shares", "net_shares"),
        "short": ("short_shares", "outstanding_shares"),
        "price": ("open", "high", "low", "close", "volume")}
MANIFEST_VERSION = 1


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def safe_url(value):
    # Use the public source landing page. No tokens, query parameters or credentials.
    u = urlsplit(value)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError("source must be an HTTPS landing page without credentials, query or fragment")
    return value


def private_path(base, *parts):
    path = base.joinpath(*parts)
    if path.resolve() != path or not path.is_relative_to(base) or path.is_symlink():
        raise ValueError("refusing path outside private workspace or symlink")
    return path


def immutable(path, payload):
    # Only write under a checked private directory. Same bytes are idempotent;
    # different bytes at an existing immutable path are an integrity failure.
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as f:
            f.write(payload)
    except FileExistsError:
        if path.is_symlink() or path.read_bytes() != payload:
            raise ValueError("immutable capture collision or corruption")
    return path


def capture(root, original, kind, source, report_date, observed_at, mappings,
            *, attest_date=False, attest_rights=False, date_column=None, sheet=None, header_row=1, now=None):
    """Preserve one authorized export and explicit source date.

    observed_at is the actual retrieval time as attested by the caller,
    not the trade date or an inferred first-publication time.
    """
    root = Path(root).resolve()
    original = Path(original)
    if original.is_symlink() or not original.is_file():
        raise ValueError("original export missing or symlinked")
    if not attest_date or not attest_rights:
        raise ValueError("confirm report date and permission for private retention/use")
    if kind not in KINDS or header_row < 1:
        raise ValueError("invalid kind or header row")
    safe_url(source)
    day = iso_date(report_date).isoformat()
    observed = timestamp(observed_at)
    now = timestamp(now or datetime.now(timezone.utc).isoformat())
    if observed > now:
        raise ValueError("retrieval timestamp is in the future")
    if datetime.fromisoformat(observed).astimezone(BKK).date().isoformat() < day:
        raise ValueError("report date after retrieval")
    if not {"symbol", *FULL[kind]}.issubset(mappings):
        raise ValueError("capture requires symbol and full diagnostic field mappings")
    if original.suffix.lower() not in (".csv", ".xlsx"):
        raise ValueError("capture expects CSV or XLSX")
    payload = original.read_bytes()
    original_sha = digest(payload)
    work = workspace(root)
    forward = private_path(work, "forward")
    forward.mkdir(exist_ok=True)
    # Parse a frozen copy first, never the mutable user file. Stage into a
    # temporary quarantine root so invalid data cannot enter real imports.
    with tempfile.TemporaryDirectory(dir=forward, prefix=".validate-") as td:
        temp_root = Path(td).resolve()
        frozen = temp_root / original.name
        frozen.write_bytes(payload)
        staged, count = stage(frozen, temp_root, kind, source, observed,
                              None if date_column else day, date_column, mappings, sheet, header_row)
        canonical = staged.read_bytes()
        normalized = import_records(staged, temp_root)
        if len(normalized) != count or any(r["trade_date"] != day or
                r["original_sha256"] != original_sha for r in normalized):
            raise ValueError("capture date or original checksum mismatch")
    original_path = private_path(forward, "originals", original_sha, original.name)
    import_path = private_path(work, "imports", staged.name)
    manifest = {
        "schema_version": MANIFEST_VERSION, "kind": kind, "report_date": day,
        "observed_at": observed, "source_url": source, "date_attested": True,
        "private_rights_attested": True, "first_publication_verified": False,
        "original_path": original_path.relative_to(work).as_posix(),
        "original_sha256": original_sha, "import_path": import_path.relative_to(work).as_posix(),
        "import_sha256": digest(canonical), "rows": count, "mappings": dict(mappings),
        "sheet": sheet, "header_row": header_row, "date_column": date_column,
    }
    manifest_bytes = json_bytes(manifest)
    capture_id = digest(manifest_bytes)
    manifest_path = private_path(forward, "captures", capture_id + ".json")
    # Keep original and normalized evidence immutable. The manifest is the
    # completion marker, written last; a retry of the same capture is safe.
    immutable(original_path, payload)
    immutable(import_path, canonical)
    immutable(manifest_path, manifest_bytes)
    return capture_id, count


def verify_captures(root):
    work = root / "quantlab_work"
    if not work.exists():
        return [], []
    if work.resolve() != work:
        raise ValueError("refusing symlinked workspace")
    forward = private_path(work, "forward")
    folder = private_path(forward, "captures")
    good, errors = [], []
    for path in sorted(folder.glob("*.json")):
        try:
            if path.resolve() != path:
                raise ValueError("symlinked manifest")
            payload = path.read_bytes()
            if digest(payload) != path.stem:
                raise ValueError("manifest checksum mismatch")
            m = json.loads(payload)
            if m["schema_version"] != MANIFEST_VERSION or m["date_attested"] is not True or m["private_rights_attested"] is not True:
                raise ValueError("invalid capture attestation")
            original = private_path(work, m["original_path"])
            imp = private_path(work, m["import_path"])
            if not original.is_relative_to(forward / "originals") or not imp.is_relative_to(work / "imports"):
                raise ValueError("invalid capture paths")
            if digest(original.read_bytes()) != m["original_sha256"] or digest(imp.read_bytes()) != m["import_sha256"]:
                raise ValueError("original/import checksum mismatch")
            rows = import_records(imp, root)
            if len(rows) != m["rows"] or any(
                r["kind"] != m["kind"] or r["trade_date"] != m["report_date"] or
                r["observed_at"] != m["observed_at"] or r["source_url"] != m["source_url"] or
                r["original_sha256"] != m["original_sha256"] for r in rows
            ):
                raise ValueError("manifest/import metadata mismatch")
            good.append({"kind": m["kind"], "report_date": m["report_date"],
                         "observed_at": m["observed_at"], "rows": m["rows"]})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append({"capture": path.name, "error": str(exc)})
    return good, errors


def read_cutoffs(root):
    """Optional user-attested conservative deadline before next-session entry.

    A calendar defines sessions; do not infer weekdays/holidays or open times.
    No claim that these user-supplied timestamps are independently verified.
    """
    work = root / "quantlab_work"
    calendar = work / "calendar.csv"
    cutoffs = work / "forward" / "cutoffs.csv"
    if any(p.resolve() != p for p in (calendar, cutoffs)):
        raise ValueError("refusing symlinked calendar/cutoffs")
    days = []
    if calendar.exists():
        with calendar.open(encoding="utf-8-sig", newline="") as f:
            days = [iso_date(r["trade_date"]).isoformat() for r in csv.DictReader(f)]
        if not days or len(days) != len(set(days)):
            raise ValueError("calendar empty or contains duplicate sessions")
    days.sort()
    successors = dict(zip(days, days[1:]))
    out = {}
    if cutoffs.exists():
        with cutoffs.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                day = iso_date(row["trade_date"]).isoformat()
                cutoff = timestamp(row["decision_cutoff"])
                safe_url(row["source_url"])
                if day in out or day not in successors or datetime.fromisoformat(cutoff).astimezone(BKK).date().isoformat() != successors[day]:
                    raise ValueError("cutoff requires unique session and actual next session from calendar")
                out[day] = cutoff
    return days, out


def full_status(row):
    if row is None:
        return "missing"
    if row["date_evidence"] not in TRUSTED_DATE_EVIDENCE:
        return "date_unverified"
    kind = row["kind"]
    if any(row.get(k) is None for k in FULL[kind]):
        return "fields_missing"
    if kind == "price":
        o, h, l, c = (Decimal(row[k]) for k in ("open", "high", "low", "close"))
        if min(o, h, l, c) <= 0 or l > min(o, c) or h < max(o, c) or row["volume"] <= 0:
            return "price_invalid_for_entry"
    if kind == "nvdr":
        if row["total_shares"] != row["buy_shares"] + row["sell_shares"] or row["net_shares"] != row["buy_shares"] - row["sell_shares"]:
            return "inconsistent_flow"
    return "date_and_fields_complete"


def summarize(rows, deadline, *, strict=False):
    # Select latest vintage before classifying; never fall back from a
    # newer incomplete or unverified vintage, never use legacy close.
    latest = {}
    for r in rows:
        when = r["observed_at"]
        if r["kind"] not in KINDS or not when or when > deadline or (strict and when == deadline):
            continue
        key = (r["symbol"], r["kind"])
        if key not in latest or when > latest[key]["observed_at"]:
            latest[key] = r
    syms = {key[0] for key in latest}
    counts = {kind: Counter() for kind in KINDS}
    joined = 0
    for sym in syms:
        statuses = [full_status(latest.get((sym, kind))) for kind in KINDS]
        for kind, status in zip(KINDS, statuses):
            counts[kind][status] += 1
        joined += all(s == "date_and_fields_complete" for s in statuses)
    return {"candidate_symbols": len(syms), "status_counts": {k: dict(v) for k, v in counts.items()},
            "three_source_exact_date_complete": joined}


def readiness(root, as_of):
    root = Path(root).resolve()
    as_of = timestamp(as_of)
    rows, input_errors, inputs = collect(root)
    manifests, manifest_errors = verify_captures(root)
    days, cutoffs = read_cutoffs(root)
    # Keep reports for missing calendar sessions too. Candidate count is
    # only the union of observed symbols, not a historical universe.
    groups = defaultdict(list)
    as_of_day = datetime.fromisoformat(as_of).astimezone(BKK).date().isoformat()
    for row in rows:
        if row["trade_date"] <= as_of_day:
            groups[row["trade_date"]].append(row)
    report = []
    for day in sorted(set(groups) | {d for d in days if d <= as_of_day}):
        cutoff = cutoffs.get(day)
        # If decision deadline is not yet reached, don't claim completion.
        before = summarize(groups[day], cutoff, strict=True) if cutoff and cutoff <= as_of else None
        report.append({"trade_date": day, "calendar_status": ("session" if day in days else "outside_calendar") if days else "unknown",
                       "as_retrieved": summarize(groups[day], as_of),
                       "decision_cutoff": cutoff, "before_supplied_cutoff": before})
    valid = not input_errors and not manifest_errors
    eligible = sum((r["before_supplied_cutoff"] or {}).get("three_source_exact_date_complete", 0)
                   for r in report if r["calendar_status"] == "session")
    # An input-integrity error invalidates all completeness claims; leave
    # errors visible without emitting potentially corrupted diagnostics.
    return {
        "schema_version": 1, "as_of": as_of, "scope": "private_diagnostic_only",
        "observations": len(rows), "inputs": inputs, "input_errors": input_errors,
        "verified_capture_manifests": len([m for m in manifests if m["observed_at"] <= as_of]),
        "manifest_errors": manifest_errors, "diagnostic_valid": valid,
        "calendar_sessions": len(days), "calendar_sessions_as_of": sum(d <= as_of_day for d in days),
        "supplied_cutoffs": len(cutoffs), "sessions": report if valid else [],
        "three_source_complete_as_retrieved": sum(r["as_retrieved"]["three_source_exact_date_complete"] for r in report) if valid else None,
        "three_source_complete_before_supplied_cutoff": eligible if valid else None,
        "backtest_ready": False,
        "blockers": ["Diagnostic keys are not a complete effective-dated market universe.",
                     "Retrieval is not first publication; user-attested cutoffs need independent validation.",
                     "Need at least six months, benchmark, instrument/CA/delisting data, actual next-open execution and costs.",
                     "Verify rights, coverage, data quality and PROTOCOL.md before event study or production use."],
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default=".")
    cmd = p.add_subparsers(dest="command", required=True)
    c = cmd.add_parser("capture", help="capture one authorized report into private storage")
    c.add_argument("file")
    c.add_argument("--kind", choices=KINDS, required=True)
    c.add_argument("--source", required=True)
    c.add_argument("--report-date", required=True)
    c.add_argument("--observed-at", required=True)
    c.add_argument("--field", action="append", required=True, metavar="CANONICAL=EXPORT_HEADER")
    c.add_argument("--date-column", help="verify each row date against report-date (when present)")
    c.add_argument("--sheet")
    c.add_argument("--header-row", type=int, default=1)
    c.add_argument("--attest-date", action="store_true", required=True)
    c.add_argument("--attest-rights", action="store_true", required=True)
    q = cmd.add_parser("readiness", help="read-only diagnostic; no certification")
    q.add_argument("--as-of", required=True)
    q.add_argument("--write-report", action="store_true", help="save private readiness.json")
    args = p.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        if args.command == "capture":
            mapping = {}
            for item in args.field:
                k, v = item.split("=", 1)
                if k in mapping:
                    raise ValueError("duplicate mapping")
                mapping[k] = v
            cap, count = capture(root, Path(args.file), args.kind, args.source, args.report_date,
                                 args.observed_at, mapping, attest_date=args.attest_date,
                                 attest_rights=args.attest_rights, date_column=args.date_column, sheet=args.sheet, header_row=args.header_row)
            result = {"capture_id": cap, "rows": count, "backtest_ready": False}
        else:
            result = readiness(root, args.as_of)
            if args.write_report:
                forward = private_path(workspace(root), "forward")
                forward.mkdir(exist_ok=True)
                write_atomic(private_path(forward, "readiness.json"), json_bytes(result).decode("utf-8"))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2 if result.get("input_errors") or result.get("manifest_errors") else 0
    except (ValueError, TypeError, KeyError, OSError, IndexError) as exc:
        p.exit(2, f"Phase 2C.2 error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
