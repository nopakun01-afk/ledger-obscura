import csv
import json
import tempfile
import unittest
from pathlib import Path

from quantlab.phase2a import calendar_audit, collect, main, make_report, number, raw_records
from quantlab.stage_export import stage


class Phase2ATest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.folder=self.root/"data/raw/2026-12-14"
        self.folder.mkdir(parents=True)
    def tearDown(self):
        self.tmp.cleanup()
    def raw(self, kind, rows, header):
        p=self.folder/f"set_{kind}.json"
        url={"nvdr":"nvdr/trading-by-stock","short":"short-sales/total-short-sales"}[kind]
        p.write_text(json.dumps({"source":"https://www.set.or.th/th/market/statistics/"+url,
             "fetched_at":"2026-12-15T08:40:00+07:00","rows":rows,"header_text":header}),encoding="utf-8")
        return p
    def test_nvdr_unverified_and_dash(self):
        p=self.raw("nvdr",[["AAI","-\t100\t100\t-100","1.3"]],"1-1 จาก 1 รายการ")
        r=raw_records(p,self.root)[0]
        self.assertIsNone(r["buy_shares"])
        self.assertEqual(r["net_shares"],-100)
        self.assertEqual(r["date_evidence"],"folder_only")
    def test_short_valid_date(self):
        r=raw_records(self.raw("short",[["AAI","-\t-\t-","-","-","-\t1,800\t1,800","0.00%"]],
                   "ข้อมูลวันที่ 14 ธ.ค. 2569"),self.root)[0]
        self.assertIsNone(r["short_shares"])
        self.assertEqual(r["outstanding_shares"],1800)
        self.assertEqual(r["date_evidence"],"header_confirmed")
    def test_wrong_dates(self):
        p=self.raw("short",[["AAI","0 0 0","0","0","0 0 0","0"]],"วันที่ 13 ธ.ค. 2569")
        with self.assertRaisesRegex(ValueError,"disagree"):
            raw_records(p,self.root)
    def test_paginated_incomplete(self):
        p=self.raw("nvdr",[["AAI","0 0 0 0","0"]],"1-1 จาก 2 รายการ")
        with self.assertRaisesRegex(ValueError,"pagination"):
            raw_records(p,self.root)
    def test_duplicate_rows(self):
        p=self.raw("nvdr",[["AAI","0 0 0 0","0"]]*2,"")
        with self.assertRaisesRegex(ValueError,"duplicate"):
            raw_records(p,self.root)
    def test_numeric_validation(self):
        self.assertEqual(number("0.00%","short_pct"),"0.00")
        for invalid in ("abc","NaN","-1","101"):
            with self.assertRaises(ValueError):
                number(invalid,"short_pct")
    def test_stage_import_idempotent_preserves_timestamp(self):
        p=self.root/"export.csv"
        p.write_text("Code,Day,Net\nAAI,2026-12-14,-100\n",encoding="utf-8")
        args=(p,self.root,"nvdr","https://example.com/research","2026-12-17T10:00:00+07:00",
              None,"Day",{"symbol":"Code","net_shares":"Net"})
        target,n=stage(*args)
        self.assertEqual(n,1)
        self.assertEqual(stage(*args)[0],target)
        rows,errors,ninputs=collect(self.root)
        self.assertFalse(errors)
        self.assertEqual(len(rows),1)
        r=rows[0]
        self.assertEqual(r["observed_at"],"2026-12-17T03:00:00.000000+00:00")
        self.assertEqual(r["net_shares"],-100)
        self.assertEqual(r["original_name"],"export.csv")
        self.assertFalse(make_report(rows,errors,ninputs)["backtest_ready"])
    def test_distinct_vintages_preserved(self):
        p=self.root/"export.csv"
        p.write_text("Code,Net\nAAI,100\n",encoding="utf-8")
        for observed in ["2026-12-15T09:00:00+07:00","2026-12-16T09:00:00+07:00"]:
            stage(p,self.root,"nvdr","https://example.com",observed,"2026-12-14",None,
                  {"symbol":"Code","net_shares":"Net"})
        rows,errors,ninputs=collect(self.root)
        self.assertFalse(errors)
        self.assertEqual(len(rows),2)
        self.assertEqual(make_report(rows,errors,ninputs)["coverage"][0]["symbols"],1)
    def test_conflicting_vintage_excluded(self):
        p=self.root/"export.csv"
        for v in [1,2]:
            p.write_text(f"Code,Net\nAAI,{v}\n",encoding="utf-8")
            stage(p,self.root,"nvdr","https://example.com","2026-12-15T09:00:00+07:00",
                  "2026-12-14",None,{"symbol":"Code","net_shares":"Net"})
        rows,errors,_=collect(self.root)
        self.assertFalse(rows)
        self.assertEqual(len(errors),1)
    def test_calendar_does_not_infer_missing_sessions(self):
        out=self.root/"quantlab_work"
        out.mkdir()
        (out/"calendar.csv").write_text("trade_date\n2026-12-14\n2026-12-15\n")
        r=calendar_audit(self.root,[])
        self.assertEqual(r["expected_sessions"],2)
        self.assertEqual(r["per_kind"]["short"]["missing_days"],["2026-12-14","2026-12-15"])
    def test_output_only_isolated(self):
        p=self.raw("nvdr",[["AAI","0 0 0 0","0"]],"")
        before=p.read_bytes()
        self.assertEqual(main(["--root",str(self.root)]),0)
        self.assertEqual(before,p.read_bytes())
        self.assertTrue((self.root/"quantlab_work/audit.json").is_file())
        self.assertFalse((self.root/"data.json").exists())


if __name__ == "__main__":
    unittest.main()
