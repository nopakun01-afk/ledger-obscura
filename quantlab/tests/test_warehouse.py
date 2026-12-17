import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from quantlab.phase2a import timestamp
from quantlab.stage_export import stage
from quantlab.warehouse import build, connect_read_only, asof_panel, export_panel, instrument_records


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.folder=self.root/"data/raw/2026-12-14"
        self.folder.mkdir(parents=True)
    def tearDown(self):
        self.tmp.cleanup()
    def stage(self,kind,day,time,cols,values):
        path=self.root/"export.csv"
        path.write_text("symbol,"+",".join(cols)+"\nAAI,"+",".join(values)+"\n",encoding="utf-8")
        return stage(path,self.root,kind,"https://example.com/source",time,day,None,
                     {k:k for k in ["symbol",*cols]})
    def raw(self,kind,rows,header):
        path=self.folder/f"set_{kind}.json"
        u={"nvdr":"nvdr/trading-by-stock","short":"short-sales/total-short-sales"}[kind]
        path.write_text(json.dumps({"source":"https://www.set.or.th/th/market/statistics/"+u,
                    "fetched_at":"2026-12-15T09:00:00+07:00","rows":rows,"header_text":header}))
        return path
    def panel(self,cutoff="2026-12-17T12:00:00+07:00"):
        db=connect_read_only(self.root)
        try:
            return list(asof_panel(db,cutoff))
        finally:
            db.close()
    def test_exact_join_complete(self):
        self.stage("nvdr","2026-12-14","2026-12-15T09:00:00+07:00",["net_shares"],["100"])
        self.stage("short","2026-12-14","2026-12-15T09:01:00+07:00",
                   ["short_shares","outstanding_shares"],["0","300"])
        self.stage("price","2026-12-14","2026-12-15T09:02:00+07:00",["open","close","volume"],["2.12","2.35","1000"])
        path,r=build(self.root)
        self.assertEqual(r["observations"],3)
        row=self.panel()[0]
        self.assertEqual(row["nvdr_net_shares"],100)
        self.assertEqual(row["short_short_shares"],0)
        self.assertEqual(row["price_close"],"2.35")
        self.assertTrue(row["three_source_data_complete"])
        self.assertFalse(row["backtest_ready"])
        self.assertEqual(row["instrument_status"],"unclassified")
        self.assertTrue(row["nvdr_original_sha256"])
        self.assertTrue(path.is_file())
    def test_no_future_revision(self):
        for time,val in [("2026-12-15T09:00:00+07:00","100"),("2026-12-17T10:00:00+07:00","900")]:
            self.stage("nvdr","2026-12-14",time,["net_shares"],[val])
        build(self.root)
        self.assertEqual(self.panel("2026-12-16T12:00:00+07:00")[0]["nvdr_net_shares"],100)
        self.assertEqual(self.panel()[0]["nvdr_net_shares"],900)
        self.assertEqual(self.panel("2026-12-14T18:00:00+07:00"),[])
    def test_no_forward_fill_or_stale_fallback(self):
        self.stage("nvdr","2026-12-14","2026-12-15T09:00:00+07:00",["net_shares"],["100"])
        self.stage("nvdr","2026-12-14","2026-12-16T09:00:00+07:00",["net_shares"],["-"])
        self.stage("price","2026-12-15","2026-12-16T09:00:00+07:00",["open","close","volume"],["2.0","2.1","100"])
        build(self.root)
        rows=self.panel()
        self.assertEqual(rows[0]["nvdr_status"],"core_missing")
        self.assertIsNone(rows[0]["nvdr_net_shares"])
        self.assertEqual(rows[0]["price_status"],"missing")
        self.assertEqual(rows[1]["nvdr_status"],"missing")
    def test_unverified_quarantined(self):
        self.raw("nvdr",[["AAI","10 0 10 10","1.0"]],"1-1 จาก 1 รายการ")
        build(self.root)
        row=self.panel()[0]
        self.assertEqual(row["nvdr_status"],"date_unverified")
        self.assertIsNone(row["nvdr_net_shares"])
        self.assertTrue(row["nvdr_observation_id"])
    def test_legacy_price_excluded(self):
        d=self.root/"history"
        d.mkdir()
        (d/"2026-12-14.json").write_text(json.dumps({"date":"2026-12-14","stocks":[{"symbol":"AAI","close":3.5}]}))
        self.raw("short",[["AAI","0 0 0","0","0","0 0 100","1"]],"ข้อมูลวันที่ 14 ธ.ค. 2569")
        _,report=build(self.root)
        self.assertEqual(report["by_kind"]["legacy_price"]["observations"],1)
        self.assertEqual(self.panel()[0]["price_status"],"missing")
    def test_archive_retains_prior_raw_vintage(self):
        p=self.raw("short",[["AAI","0 0 0","0","0","0 0 100","1"]],"ข้อมูลวันที่ 14 ธ.ค. 2569")
        build(self.root)
        older=self.panel()[0]
        obj=json.loads(p.read_text())
        obj["fetched_at"]="2026-12-16T09:00:00+07:00"
        obj["rows"][0][4]="0 0 200"
        p.write_text(json.dumps(obj))
        _,report=build(self.root)
        self.assertEqual(report["observations"],2)
        old=self.panel("2026-12-15T12:00:00+07:00")[0]
        self.assertEqual(old["short_outstanding_shares"],100)
        self.assertEqual(older["short_observation_id"],old["short_observation_id"])
        self.assertEqual(self.panel()[0]["short_outstanding_shares"],200)
    def test_archive_tamper_rejected(self):
        self.raw("nvdr",[["AAI","10 0 10 10","1.0"]],"")
        db,_=build(self.root)
        before=db.read_bytes()
        archived=next((self.root/"quantlab_work/archive").glob("*/data/raw/*/set_nvdr.json"))
        archived.write_text("{}")
        with self.assertRaisesRegex(ValueError,"checksum"):
            build(self.root)
        self.assertEqual(db.read_bytes(),before)
    def test_invalid_source_preserves_previous_warehouse(self):
        p=self.raw("nvdr",[["AAI","10 0 10 10","1.0"]],"")
        db,_=build(self.root)
        before=hashlib.sha256(db.read_bytes()).digest()
        p.write_text("broken")
        with self.assertRaises(ValueError):
            build(self.root)
        self.assertEqual(hashlib.sha256(db.read_bytes()).digest(),before)
    def test_rebuild_idempotent_and_panel_csv(self):
        self.stage("nvdr","2026-12-14","2026-12-15T09:00:00+07:00",["net_shares"],["0"])
        _,r1=build(self.root)
        _,r2=build(self.root)
        self.assertEqual(r1["observations"],r2["observations"])
        path,summary=export_panel(self.root,"2026-12-17T12:00:00+07:00")
        self.assertEqual(summary["rows"],1)
        with path.open() as f:
            r=next(csv.DictReader(f))
        self.assertEqual(r["nvdr_net_shares"],"0")
        self.assertEqual(r["short_short_shares"],"")
    def test_calendar_and_instrument_asof(self):
        self.stage("nvdr","2026-12-14","2026-12-15T09:00:00+07:00",["net_shares"],["100"])
        work=self.root/"quantlab_work"
        (work/"calendar.csv").write_text("trade_date\n2026-12-14\n")
        p=work/"instrument_master.csv"
        p.write_text("symbol,instrument_id,security_type,sector,valid_from,valid_to,observed_at,source_url\n"
            "AAI,ID-1,common,FOOD,2026-01-01,,2026-12-15T10:00:00+07:00,https://example.com/master\n"
            "AAI,ID-2,common,OTHER,2026-12-16,,2026-12-17T10:00:00+07:00,https://example.com/master\n")
        build(self.root)
        row=self.panel("2026-12-16T12:00:00+07:00")[0]
        self.assertEqual(row["calendar_status"],"session")
        self.assertEqual(row["instrument_id"],"ID-1")
        self.assertEqual(row["instrument_sector"],"FOOD")
        self.assertEqual(self.panel()[0]["instrument_status"],"unclassified")
    def test_instrument_overlaps_rejected(self):
        self.stage("nvdr","2026-12-14","2026-12-15T09:00:00+07:00",["net_shares"],["100"])
        p=self.root/"quantlab_work/instrument_master.csv"
        p.write_text("symbol,instrument_id,security_type,sector,valid_from,valid_to,observed_at,source_url\n"
             "AAI,1,common,FOOD,2026-01-01,,2026-12-15T10:00:00+07:00,https://example.com\n"
             "AAI,2,common,FOOD,2026-02-01,,2026-12-15T10:00:00+07:00,https://example.com\n")
        with self.assertRaisesRegex(ValueError,"overlapping"):
            build(self.root)


if __name__=="__main__":
    unittest.main()
