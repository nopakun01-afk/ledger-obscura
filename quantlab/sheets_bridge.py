"""Phase 2C.3: reconcile a private Google Sheets values snapshot to originals.

Offline JSON only, no Google credentials/API, no public links. The Sheet is a
mutable staging area, never canonical evidence. Only original SET XLSX data
that matches every flow row and manifest is captured. Web-only prices are
reported as quarantined, not imported into the warehouse.
"""
import argparse
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from .phase2a import FIELDS, SOURCE, iso_date, symbol, timestamp
from .set_export import prepare_set_capture, persist_set_capture

BASE = ("trade_date", "symbol", "observed_at", "capture_id", "date_evidence", "track")
HEADERS = {
    "NVDR": BASE + ("buy_shares", "sell_shares", "total_shares", "net_shares", "nvdr_pct"),
    "Short_SI": BASE + ("short_shares", "outstanding_shares", "local_short_shares", "nvdr_short_shares",
                        "short_value_baht", "short_pct", "local_outstanding_shares",
                        "nvdr_outstanding_shares", "outstanding_pct"),
    "OHLCV": BASE + ("open", "high", "low", "close", "volume", "adjusted_close"),
    "Capture_Log": ("capture_id", "kind", "report_date", "observed_at", "source_url", "original_file",
                    "original_sha256", "row_count", "date_evidence", "track", "rights_attested", "status"),
}
TAB_KIND = {"NVDR": "nvdr", "Short_SI": "short", "OHLCV": "price"}
TRACKS = {"backfill_as_retrieved", "forward_capture"}
MAX_SNAPSHOT = 25_000_000
MAX_ROWS = 25_000


def clean_snapshot(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1 or not isinstance(snapshot.get("tabs"), dict):
        raise ValueError("expected schema_version=1 and tabs")
    tabs = snapshot["tabs"]
    clean = {}
    for name, headers in HEADERS.items():
        values = tabs.get(name)
        if not isinstance(values, list) or not values or tuple(values[0]) != headers:
            raise ValueError(f"unexpected {name} header (must start at row 5, col B)")
        if len(values) > MAX_ROWS + 1:
            raise ValueError("snapshot exceeds pilot row limit; use per-capture chunks")
        data = []
        for raw in values[1:]:
            if not isinstance(raw, list) or len(raw) > len(headers):
                raise ValueError(f"invalid {name} row shape")
            if all(v is None or v == "" for v in raw):
                continue
            padded = raw + [None] * (len(headers) - len(raw))
            data.append(dict(zip(headers, padded)))
        clean[name] = data
    return clean


def expected_number(expected, actual, field):
    """Sheet numeric values only; blanks stay missing; exact shares.

    Decimal/float comparison tolerance is for Sheets serialization, not a
    rounding policy for market data. The original's value is persisted.
    """
    if expected is None:
        return actual is None or actual == ""
    if type(actual) not in (int, float):
        return False
    a, b = Decimal(str(expected)), Decimal(str(actual))
    if not a.is_finite() or not b.is_finite():
        return False
    if field.endswith("_shares") or field == "volume":
        return a == b and b == b.to_integral_value()
    return abs(a - b) <= max(Decimal("1e-8"), abs(a) * Decimal("1e-12"))


def safe_original(directory, filename):
    if not isinstance(filename, str) or not filename or filename in (".", "..") or any(x in filename for x in ("/", "\\", ":")):
        raise ValueError("original_file must be a basename, not a path")
    path = directory / filename
    if path.resolve() != path or not path.is_file():
        raise ValueError("original export missing/symlinked; no capture")
    return path


def validate_snapshot(snapshot, originals_dir, *, now=None):
    """Validate entire input before writing anything. Return private plans and aggregate report."""
    directory = Path(originals_dir).resolve()
    if not directory.is_dir():
        raise ValueError("originals directory missing")
    tabs = clean_snapshot(snapshot)
    logs = {}
    for x in tabs["Capture_Log"]:
        cap = x["capture_id"]
        if not isinstance(cap, str) or not cap or cap in logs:
            raise ValueError("blank or duplicate capture_id in Capture_Log")
        if x["kind"] not in TAB_KIND.values() or x["track"] not in TRACKS:
            raise ValueError("unsupported capture kind or track")
        if type(x["row_count"]) not in (int, float) or x["row_count"] <= 0 or x["row_count"] != int(x["row_count"]):
            raise ValueError("invalid Capture_Log row_count")
        x["day"] = iso_date(x["report_date"]).isoformat()
        x["observed"] = timestamp(x["observed_at"])
        logs[cap] = x

    grouped = defaultdict(list)
    for tab, kind in TAB_KIND.items():
        for row in tabs[tab]:
            cap = row["capture_id"]
            if not isinstance(cap, str) or cap not in logs:
                raise ValueError(f"{tab}: missing/unknown capture_id")
            log = logs[cap]
            if (kind != log["kind"] or iso_date(row["trade_date"]).isoformat() != log["day"] or
                    timestamp(row["observed_at"]) != log["observed"] or
                    row["date_evidence"] != log["date_evidence"] or row["track"] != log["track"]):
                raise ValueError(f"{tab}: row metadata differs from Capture_Log")
            if symbol(row["symbol"]) != row["symbol"]:
                raise ValueError("noncanonical Sheet symbol")
            grouped[cap].append(row)

    plans, summaries, quarantined = [], [], []
    # Detect duplicating the same original and vintage under a different
    # user-controlled capture_id.
    identities = set()
    flow_vintages = set()
    for cap, log in logs.items():
        group = grouped.get(cap, [])
        if len(group) != log["row_count"] or len({r["symbol"] for r in group}) != len(group):
            raise ValueError("Capture_Log row_count mismatch or duplicate symbol")
        sha = log["original_sha256"]
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise ValueError("missing/invalid original SHA-256")
        identity = (log["kind"], log["day"], log["observed"], sha)
        if identity in identities:
            raise ValueError("duplicate original capture/vintage")
        identities.add(identity)
        if log["kind"] == "price":
            # This prototype only supports the verified SET flow XLSX
            # layouts. Price web observations cannot enter the warehouse.
            quarantined.append({"kind": "price", "date": log["day"], "rows": len(group),
                               "reason": "no supported original price export verification"})
            continue
        vintage = (log["kind"], log["day"], log["observed"])
        if vintage in flow_vintages:
            raise ValueError("ambiguous flow vintage across captures")
        flow_vintages.add(vintage)
        if log["date_evidence"] != "header_confirmed" or log["source_url"] != SOURCE[log["kind"]]:
            raise ValueError("flow capture must have exact official source, verified header")
        path = safe_original(directory, log["original_file"])
        prepared = prepare_set_capture(path, log["kind"], log["day"], log["observed"], now=now)
        if prepared["original_sha256"] != sha:
            raise ValueError("original SHA-256 mismatch")
        original = {row["symbol"]: row for row in prepared["rows"]}
        if set(original) != {row["symbol"] for row in group}:
            raise ValueError("Sheet symbol coverage differs from original")
        for r in group:
            expected = original[r["symbol"]]
            if any(not expected_number(expected[k], r.get(k), k) for k in FIELDS[log["kind"]]):
                raise ValueError(f"Sheet values differ from original for {log['kind']} {log['day']} {r['symbol']}")
        plans.append(prepared)
        summaries.append({"kind": log["kind"], "date": log["day"], "rows": len(group),
                          "first_publication_verified": False})
    if not plans:
        raise ValueError("no verified original flow captures")
    return plans, {"schema_version": 1, "matched_captures": len(plans),
                   "matched_flow_rows": sum(s["rows"] for s in summaries), "captures": summaries,
                   "quarantined_price_rows": sum(x["rows"] for x in quarantined),
                   "quarantined": quarantined, "backtest_ready": False,
                   "scope": "private, as-retrieved original reconciliation only"}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", help="local JSON snapshot of private Sheet values, headers from B5")
    p.add_argument("--originals-dir", required=True)
    p.add_argument("--root", default=".")
    p.add_argument("--apply", action="store_true", help="store verified originals/imports/manifests privately")
    p.add_argument("--attest-rights", action="store_true",
                   help="confirm permission for private retention/use; never inferred from a Sheet cell")
    p.add_argument("--build-warehouse", action="store_true", help="rebuild private Phase 2B database after apply")
    a = p.parse_args(argv)
    try:
        if a.build_warehouse and not a.apply or a.apply and not a.attest_rights:
            raise ValueError("warehouse requires apply; apply requires explicit private rights confirmation")
        file = Path(a.snapshot)
        if file.stat().st_size > MAX_SNAPSHOT:
            raise ValueError("snapshot too large; pilot chunks only")
        plans, report = validate_snapshot(json.loads(file.read_text(encoding="utf-8")), a.originals_dir)
        report["applied"] = False
        if a.apply:
            root = Path(a.root).resolve()
            for plan in plans:
                persist_set_capture(root, plan, attest_rights=a.attest_rights)
            report["applied"] = True
            if a.build_warehouse:
                from .warehouse import build
                _, audit = build(root)
                report["warehouse_observations"] = audit["observations"]
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError, IndexError, zipfile.BadZipFile, ET.ParseError) as exc:
        p.exit(2, f"Sheets bridge error: {exc}\n")


if __name__ == "__main__":
    main()
