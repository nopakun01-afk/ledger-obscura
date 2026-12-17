"""Phase 2B: local, point-in-time-safe research warehouse prototype.

Builds a private SQLite file from Phase 2A observations. This is not a
production scanner and does not infer trading signals. Never writes to
data.json, history, data/raw, workflow, website or LINE.
"""
import argparse
import csv
import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .phase2a import ALL_METRICS, CORE, META, TRUSTED_DATE_EVIDENCE, calendar_audit, collect, iso_date, symbol, timestamp

KINDS = ("nvdr", "short", "price")
SCHEMA_VERSION = 2
SHARE_FIELDS = {k for k in ALL_METRICS if k.endswith("_shares") or k == "volume"}
PROVENANCE = ("observation_id", "observed_at", "source_url", "date_evidence", "input_sha256", "input_path",
              "original_sha256", "original_name")
DB_FILE = "quantlab.sqlite3"
REPORT_FILE = "warehouse_audit.json"
PANEL_FILE = "asof_panel.csv"

SCHEMA = f"""
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE observations (
   observation_id TEXT PRIMARY KEY,
   kind TEXT NOT NULL CHECK(kind IN ('nvdr','short','price','legacy_price')),
   trade_date TEXT NOT NULL,
   symbol TEXT NOT NULL,
   observed_at TEXT,
   source_url TEXT NOT NULL,
   date_evidence TEXT NOT NULL CHECK(date_evidence IN ('header_confirmed','export_attested','folder_only','snapshot_only')),
   input_path TEXT NOT NULL,
   input_sha256 TEXT NOT NULL,
   original_sha256 TEXT,
   original_name TEXT,
   version TEXT NOT NULL,
   {", ".join(f'"{k}" ' + ("INTEGER" if k in SHARE_FIELDS else "TEXT") for k in ALL_METRICS)},
   UNIQUE(kind,trade_date,symbol,observed_at)
);
CREATE INDEX observations_asof ON observations(kind,trade_date,symbol,observed_at);
CREATE INDEX observations_date ON observations(trade_date,symbol);
CREATE TABLE sessions (trade_date TEXT PRIMARY KEY);
CREATE TABLE instruments (
  symbol TEXT NOT NULL,
  instrument_id TEXT NOT NULL,
  security_type TEXT NOT NULL,
  sector TEXT,
  valid_from TEXT NOT NULL,
  valid_to TEXT,
  observed_at TEXT NOT NULL,
  source_url TEXT NOT NULL,
  input_sha256 TEXT NOT NULL,
  PRIMARY KEY(symbol,observed_at,valid_from)
);
CREATE INDEX instruments_asof ON instruments(symbol,observed_at,valid_from);
CREATE VIEW date_supported AS
 SELECT * FROM observations
 WHERE observed_at IS NOT NULL AND date_evidence IN ('header_confirmed','export_attested')
 AND kind != 'legacy_price';
"""


def workspace(root):
    path = root/"quantlab_work"
    if path.resolve() != path:
        raise ValueError("refusing symlinked quantlab_work")
    path.mkdir(exist_ok=True)
    return path


def out_path(path, name):
    result = path/name
    if result.is_symlink():
        raise ValueError(f"refusing symlinked output: {name}")
    return result


def observation_id(row):
    # Source identity + actual retrieval vintage. Hash the normalized content
    # to detect a changed input, including values and source provenance.
    body = json.dumps({k:row.get(k) for k in (*META,*ALL_METRICS) if k!="input_path"},
                      ensure_ascii=False,sort_keys=True,separators=(",",":"))
    return hashlib.sha256(body.encode()).hexdigest()


def write_atomic(path, content):
    # temp in same directory for atomic replacement. Never append to an earlier DB/report.
    if path.is_symlink():
        raise ValueError("refusing symlink")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".quantlab-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as f:
            f.write(content)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def archive_current(root):
    """Content-addressed copies of successfully validated current flow/price
    inputs, for future builds after production replaces a daily raw file.
    Does not make backdated data contemporaneous. No remote upload.
    """
    from .phase2a import content_hash
    work=workspace(root)
    archive=work/"archive"
    if archive.resolve()!=archive:
        raise ValueError("refusing symlinked archive")
    archive.mkdir(exist_ok=True)
    current=sorted((root/"data/raw").glob("*/set_*.json"))+sorted((work/"imports").glob("*.csv"))
    added=0
    for source in current:
        if source.resolve()!=source or not source.is_file():
            raise ValueError("refusing symlinked/non-file input")
        payload=source.read_bytes()
        digest=hashlib.sha256(payload).hexdigest()
        target=archive/digest/source.relative_to(root)
        if target.resolve()!=target:
            raise ValueError("refusing symlinked archive path")
        if target.exists():
            if content_hash(target)!=digest:
                raise ValueError("archived source checksum mismatch")
            continue
        target.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=target.parent,prefix=".archive-")
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(payload)
            os.replace(tmp,target)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        added+=1
    return added


def instrument_records(root):
    """Optional, authorized instrument timeline. Each symbol/vintage is a
    complete timeline as known at that retrieval, not a partial patch.
    Interval end is exclusive. Never infer type from ticker suffix.
    """
    from .phase2a import content_hash
    path=root/"quantlab_work"/"instrument_master.csv"
    if not path.exists():
        return []
    required={"symbol","instrument_id","security_type","sector","valid_from",
              "valid_to","observed_at","source_url"}
    types={"common","preferred","warrant","dr","etf","fund","other","unknown"}
    rows=[]
    digest=content_hash(path)
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("instrument_master.csv missing required headers")
        for r in reader:
            if not r["instrument_id"].strip() or r["security_type"].lower() not in types or not r["source_url"].startswith("https://"):
                raise ValueError("invalid instrument id, type or source URL")
            start=iso_date(r["valid_from"]).isoformat()
            end=iso_date(r["valid_to"]).isoformat() if r["valid_to"] else None
            if end and end<=start:
                raise ValueError("instrument interval end must be after start")
            rows.append((symbol(r["symbol"]),r["instrument_id"].strip(),r["security_type"].lower(),
                         r["sector"].strip() or None,start,end,timestamp(r["observed_at"]),r["source_url"],digest))
    from collections import defaultdict
    groups=defaultdict(list)
    for r in rows:
        groups[(r[0],r[6])].append(r)
    for group in groups.values():
        group.sort(key=lambda r:r[4])
        for prev,cur in zip(group,group[1:]):
            if prev[5] is None or prev[5]>cur[4]:
                raise ValueError("overlapping instrument timeline in one vintage")
    return rows


def build(root):
    """Fail closed on Phase 2A input errors. Previous database stays untouched."""
    rows, errors, inputs = collect(root)
    if errors:
        raise ValueError("Phase 2A input errors: "+json.dumps(errors,ensure_ascii=False))
    if not rows:
        raise ValueError("no observations; run Phase 2A first")
    cal = calendar_audit(root, rows)
    instruments = instrument_records(root)
    out = workspace(root)
    archived = archive_current(root)
    target = out_path(out, DB_FILE)
    report_path = out_path(out, REPORT_FILE)
    fd, tmp = tempfile.mkstemp(dir=out,prefix=".quantlab-warehouse-",suffix=".sqlite3")
    os.close(fd)
    cols=("observation_id",*META,*ALL_METRICS)
    inserts=f'INSERT INTO observations ({",".join(f""" "{k}" """ for k in cols)}) VALUES ({",".join("?" for _ in cols)})'
    built_at=datetime.now(timezone.utc).isoformat(timespec="microseconds")
    metadata={"schema_version":str(SCHEMA_VERSION),"built_at":built_at,"source_inputs":str(inputs),"new_archives":str(archived),
              "calendar_status":cal["status"],"calendar_sha256":cal.get("calendar_sha256",""),
              "backtest_ready":"false","engine":"sqlite"}
    try:
        with sqlite3.connect(tmp) as db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO metadata VALUES (?,?)",metadata.items())
            db.executemany(inserts, [(observation_id(r),*[r.get(c) for c in cols[1:]]) for r in rows])
            db.executemany("INSERT INTO instruments VALUES (?,?,?,?,?,?,?,?,?)",instruments)
            if cal["status"]=="user_supplied_calendar":
                with (out/"calendar.csv").open(encoding="utf-8-sig",newline="") as f:
                    db.executemany("INSERT INTO sessions VALUES (?)",[(iso_date(r["trade_date"]).isoformat(),) for r in csv.DictReader(f)])
            db.commit()
            if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise ValueError("database integrity check failed")
            report = audit_db(db)
            report.update({"built_at":built_at,"calendar_audit":cal,"publication_status":"private_research_only","new_archived_inputs":archived})
            if report["observations"]!=len(rows):
                raise ValueError("database row count mismatch")
        # close connection before Windows atomic replace.
        db.close()
        os.replace(tmp,target)
        write_atomic(report_path,json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return target,report


def audit_db(db):
    by_kind={}
    for row in db.execute("""
       SELECT kind,count(*),count(DISTINCT trade_date),count(DISTINCT symbol),
              SUM(CASE WHEN observed_at IS NOT NULL AND date_evidence IN ('header_confirmed','export_attested') AND kind!='legacy_price' THEN 1 ELSE 0 END)
       FROM observations GROUP BY kind ORDER BY kind
    """):
        by_kind[row[0]]={"observations":row[1],"trade_dates":row[2],"distinct_symbols":row[3],
                        "date_supported_vintages":row[4]}
    # No claim of complete historical universe.
    first,last=db.execute("SELECT min(trade_date),max(trade_date) FROM observations").fetchone()
    dates=db.execute("SELECT count(*) FROM sessions").fetchone()[0]
    return {"schema_version":SCHEMA_VERSION,"engine":"sqlite","observations":sum(v["observations"] for v in by_kind.values()),
            "first_trade_date":first,"last_trade_date":last,"by_kind":by_kind,"calendar_sessions":dates,
            "instrument_master_records":db.execute("SELECT count(*) FROM instruments").fetchone()[0],
            "backtest_ready":False,
            "blockers":["Six months of source-verified historical data and complete universe not certified.",
                        "Historical exports may contain later revisions; observed_at is actual retrieval time, not contemporaneous publication.",
                        "No verified instrument-master, benchmark, dividends, splits, delisting/return series or execution/cost model."]}


def connect_read_only(root):
    path=root/"quantlab_work"/DB_FILE
    if not path.is_file() or path.resolve()!=path:
        raise ValueError("warehouse missing/symlink; build first")
    db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    version=db.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()
    if version is None or version[0]!=str(SCHEMA_VERSION):
        db.close()
        raise ValueError("incompatible schema; rebuild")
    return db


def instrument_asof(db, sym, day, cutoff):
    # Choose latest full symbol timeline first, then look up the effective date.
    # A newer timeline that removes an interval must not resurrect an older one.
    latest=db.execute("SELECT max(observed_at) FROM instruments WHERE symbol=? AND observed_at<=?",
                      (sym,cutoff)).fetchone()[0]
    if not latest:
        return None
    row=db.execute("""SELECT * FROM instruments
        WHERE symbol=? AND observed_at=? AND valid_from<=? AND (valid_to IS NULL OR valid_to>?)""",
                   (sym,latest,day,day)).fetchone()
    return dict(row) if row else None


def asof_panel(db, cutoff, start=None, end=None, sym=None):
    """Exact date/symbol join with no forward filling and no future vintage.

    Latest observed vintage is chosen BEFORE checking date/metric evidence.
    An incomplete newer vintage is never replaced silently by an old one.
    Unknown timestamp rows (legacy_price) are stored but never used here.
    """
    cutoff=timestamp(cutoff)
    where=["observed_at IS NOT NULL","observed_at <= ?","kind IN ('nvdr','short','price')"]
    args=[cutoff]
    if start:
        where.append("trade_date >= ?")
        args.append(iso_date(start).isoformat())
    if end:
        where.append("trade_date <= ?")
        args.append(iso_date(end).isoformat())
    if start and end and start>end:
        raise ValueError("start after end")
    if sym:
        where.append("symbol = ?")
        args.append(symbol(sym))
    sql=f"""
        WITH ranked AS (
          SELECT *,ROW_NUMBER() OVER (PARTITION BY kind,trade_date,symbol ORDER BY observed_at DESC, observation_id DESC) AS rk
          FROM observations WHERE {" AND ".join(where)}
        )
        SELECT * FROM ranked WHERE rk=1 ORDER BY trade_date,symbol,kind
    """
    from .phase2a import FIELDS
    from collections import defaultdict
    by_key=defaultdict(dict)
    for obs in db.execute(sql,args):
        by_key[(obs["trade_date"],obs["symbol"])][obs["kind"]]=dict(obs)
    session_dates={r[0] for r in db.execute("SELECT trade_date FROM sessions")}
    for (day,s),sources in sorted(by_key.items()):
        out={"trade_date":day,"symbol":s,"cutoff":cutoff,
             "calendar_status":("session" if day in session_dates else "outside_calendar") if session_dates else "unknown",
             "instrument_status":"unclassified"}
        instrument=instrument_asof(db,s,day,cutoff)
        if instrument and instrument["security_type"]!="unknown":
            out["instrument_status"]="classified_as_of"
        for field in ("instrument_id","security_type","sector","observed_at","source_url","input_sha256"):
            out["instrument_"+field.removeprefix("instrument_")]=instrument.get(field) if instrument else None
        statuses=[]
        for kind in KINDS:
            r=sources.get(kind)
            if r is None:
                status="missing"
            elif r["date_evidence"] not in TRUSTED_DATE_EVIDENCE:
                status="date_unverified"
            elif all(r[k] is not None for k in CORE[kind]):
                status="date_and_core_complete"
            else:
                status="core_missing"
            statuses.append(status)
            out[f"{kind}_status"]=status
            for field in PROVENANCE:
                out[f"{kind}_{field}"]=r.get(field) if r else None
            for field in FIELDS[kind]:
                # Quarantine unverified dates (no implicit conversion to zero).
                out[f"{kind}_{field}"]=r.get(field) if r and status!="date_unverified" else None
        out["three_source_data_complete"]=all(s=="date_and_core_complete" for s in statuses)
        out["backtest_ready"]=False
        yield out


def summarize_panel(rows):
    result={"rows":0,"three_source_data_complete":0,"status_counts":{k:{} for k in KINDS},
            "backtest_ready":False}
    for row in rows:
        result["rows"]+=1
        result["three_source_data_complete"]+=int(row["three_source_data_complete"])
        for kind in KINDS:
            d=result["status_counts"][kind]
            status=row[kind+"_status"]
            d[status]=d.get(status,0)+1
    return result


def export_panel(root,cutoff,start=None,end=None,sym=None):
    from .phase2a import FIELDS
    out=workspace(root)
    target=out_path(out,PANEL_FILE)
    with connect_read_only(root) as db:
        rows=list(asof_panel(db,cutoff,start,end,sym))
    db.close()
    cols=["trade_date","symbol","cutoff","calendar_status","instrument_status","instrument_id",
          "instrument_security_type","instrument_sector","instrument_observed_at","instrument_source_url","instrument_input_sha256"]
    for kind in KINDS:
        cols += [f"{kind}_status",*[f"{kind}_{k}" for k in (*PROVENANCE,*FIELDS[kind])]]
    cols+=["three_source_data_complete","backtest_ready"]
    import io
    buffer=io.StringIO(newline="")
    writer=csv.DictWriter(buffer,fieldnames=cols)
    writer.writeheader()
    writer.writerows(rows)
    write_atomic(target,buffer.getvalue())
    return target,summarize_panel(rows)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",default=".")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("build",help="rebuild private warehouse from Phase 2A inputs")
    sub.add_parser("audit",help="read warehouse quality report")
    q=sub.add_parser("panel",help="export exact-date as-of joined research panel")
    q.add_argument("--as-of",required=True,help="actual observation cutoff with timezone")
    q.add_argument("--start")
    q.add_argument("--end")
    q.add_argument("--symbol")
    a=p.parse_args(argv)
    root=Path(a.root).resolve()
    try:
        if a.command=="build":
            _,r=build(root)
        elif a.command=="audit":
            with connect_read_only(root) as db:
                r=audit_db(db)
            db.close()
        else:
            _,r=export_panel(root,a.as_of,a.start,a.end,a.symbol)
        print(json.dumps(r,ensure_ascii=False,indent=2))
        return 0
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error) as exc:
        p.exit(2,f"Phase 2B error: {exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
