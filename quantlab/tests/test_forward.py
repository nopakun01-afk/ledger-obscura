import json
import tempfile
import unittest
from pathlib import Path

from quantlab.forward import capture, readiness, verify_captures

DAY = "2026-06-01"
NEXT = "2026-06-02"
EARLY = "2026-06-01T18:00:00+07:00"
CUTOFF = "2026-06-02T09:00:00+07:00"
LATE = "2026-06-02T12:00:00+07:00"
NOW = "2026-06-03T12:00:00+07:00"
SOURCE = "https://example.invalid/synthetic"
COLUMNS = {
    "nvdr": ("symbol", "buy_shares", "sell_shares", "total_shares", "net_shares"),
    "short": ("symbol", "short_shares", "outstanding_shares"),
    "price": ("symbol", "open", "high", "low", "close", "volume"),
}
DATA = {"nvdr": "AAA,10,4,14,6", "short": "AAA,3,12", "price": "AAA,10,12,9,11,100"}


class ForwardCaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.work = self.root / "quantlab_work"
        self.originals = self.root / "fixture"
        self.originals.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def export(self, kind, data=None, name=None, extra_date=None):
        file = self.originals / (name or (kind + ".csv"))
        cols = ",".join(COLUMNS[kind])
        row = DATA[kind] if data is None else data
        if extra_date:
            cols += ",report_date"
            row += "," + extra_date
        file.write_text(cols + "\n" + row + "\n", encoding="utf-8")
        return file

    def capture(self, kind, when=EARLY, day=DAY, data=None, **kwargs):
        f = self.export(kind, data)
        opts = dict(attest_date=True, attest_rights=True, now=NOW)
        opts.update(kwargs)
        return capture(self.root, f, kind, SOURCE, day, when,
                       {v: v for v in COLUMNS[kind]}, **opts)

    def calendar(self):
        forward = self.work / "forward"
        forward.mkdir(parents=True, exist_ok=True)
        (self.work / "calendar.csv").write_text("trade_date\n" + DAY + "\n" + NEXT + "\n2026-06-03\n", encoding="utf-8")
        (forward / "cutoffs.csv").write_text("trade_date,decision_cutoff,source_url\n" + DAY + "," + CUTOFF + "," + SOURCE + "\n", encoding="utf-8")

    def full(self):
        for kind in COLUMNS:
            self.capture(kind)

    def test_idempotent_original_and_manifest(self):
        cap, count = self.capture("nvdr")
        self.assertEqual(count, 1)
        self.assertEqual(self.capture("nvdr"), (cap, count))
        self.assertEqual(len(list((self.work / "imports").glob("*.csv"))), 1)
        m = json.loads((self.work / "forward" / "captures" / (cap + ".json")).read_text(encoding="utf-8"))
        self.assertEqual((self.work / m["original_path"]).read_bytes(), (self.originals / "nvdr.csv").read_bytes())
        self.assertFalse(m["first_publication_verified"])
        good, errors = verify_captures(self.root)
        self.assertEqual((len(good), errors), (1, []))
        self.assertFalse((self.root / "data.json").exists())
        self.assertFalse((self.root / "history").exists())

    def test_unlicensed_or_unattested_refused(self):
        for option in ("attest_date", "attest_rights"):
            with self.assertRaises(ValueError):
                self.capture("nvdr", **{option: False})
        self.assertFalse(self.work.exists())

    def test_invalid_timestamps_and_future(self):
        for when in ("2026-06-01T18:00:00", "2026-05-31T18:00:00+07:00", "2026-06-04T00:00:00+07:00"):
            with self.assertRaises(ValueError):
                self.capture("nvdr", when)
        self.assertFalse(self.work.exists())

    def test_wrong_row_date_and_unparseable_input(self):
        f = self.export("nvdr", extra_date=NEXT)
        with self.assertRaises(ValueError):
            capture(self.root, f, "nvdr", SOURCE, DAY, EARLY,
                    {v: v for v in COLUMNS["nvdr"]}, attest_date=True, attest_rights=True,
                    date_column="report_date", now=NOW)
        with self.assertRaises(ValueError):
            self.capture("short", data="AAA,nope,10")
        self.assertEqual(list((self.work / "imports").glob("*.csv")), [])

    def test_original_corruption_invalidates_report(self):
        cap, _ = self.capture("nvdr")
        m = json.loads((self.work / "forward" / "captures" / (cap + ".json")).read_text(encoding="utf-8"))
        (self.work / m["original_path"]).write_bytes(b"corrupt")
        r = readiness(self.root, NOW)
        self.assertFalse(r["diagnostic_valid"])
        self.assertEqual(len(r["manifest_errors"]), 1)
        self.assertIsNone(r["three_source_complete_as_retrieved"])

    def test_complete_diagnostic_never_certifies_backtest(self):
        self.full()
        self.calendar()
        r = readiness(self.root, NOW)
        self.assertTrue(r["diagnostic_valid"])
        self.assertFalse(r["backtest_ready"])
        self.assertEqual(r["verified_capture_manifests"], 3)
        self.assertEqual(r["three_source_complete_as_retrieved"], 1)
        self.assertEqual(r["three_source_complete_before_supplied_cutoff"], 1)
        self.assertEqual([s["trade_date"] for s in r["sessions"]], [DAY, NEXT, "2026-06-03"])
        self.assertEqual(r["sessions"][1]["as_retrieved"]["candidate_symbols"], 0)

    def test_no_calendar_or_cutoff_never_counts_timing(self):
        self.full()
        r = readiness(self.root, NOW)
        self.assertEqual(r["three_source_complete_as_retrieved"], 1)
        self.assertEqual(r["three_source_complete_before_supplied_cutoff"], 0)
        self.assertIsNone(r["sessions"][0]["before_supplied_cutoff"])

    def test_late_revision_never_leaks_to_prior_cutoff(self):
        self.full()
        self.calendar()
        self.capture("nvdr", LATE, data="AAA,10,4,14,-")  # missing net, don't restore earlier vintage
        r = readiness(self.root, NOW)
        self.assertEqual(r["three_source_complete_as_retrieved"], 0)
        self.assertEqual(r["three_source_complete_before_supplied_cutoff"], 1)
        self.assertEqual(r["sessions"][0]["as_retrieved"]["status_counts"]["nvdr"]["fields_missing"], 1)
        earlier = readiness(self.root, "2026-06-02T08:00:00+07:00")
        self.assertIsNone(earlier["sessions"][0]["before_supplied_cutoff"])
        self.assertEqual(earlier["three_source_complete_as_retrieved"], 1)

    def test_at_cutoff_is_not_before(self):
        self.capture("nvdr")
        self.capture("short")
        self.capture("price", CUTOFF)
        self.calendar()
        r = readiness(self.root, NOW)
        self.assertEqual(r["three_source_complete_before_supplied_cutoff"], 0)
        self.assertEqual(r["three_source_complete_as_retrieved"], 1)

    def test_exact_date_not_forward_filled_and_no_invalid_price(self):
        self.capture("nvdr")
        self.capture("short")
        self.capture("price", LATE, NEXT)
        self.calendar()
        r = readiness(self.root, NOW)
        self.assertEqual(r["three_source_complete_as_retrieved"], 0)
        self.capture("price", EARLY, data="AAA,10,8,9,11,100")
        r = readiness(self.root, NOW)
        self.assertEqual(r["sessions"][0]["as_retrieved"]["status_counts"]["price"]["price_invalid_for_entry"], 1)

    def test_flow_identity_and_missing_is_not_zero(self):
        self.capture("nvdr", data="AAA,10,4,14,999")
        self.capture("short", data="AAA,0,-")
        r = readiness(self.root, NOW)
        stat = r["sessions"][0]["as_retrieved"]["status_counts"]
        self.assertEqual(stat["nvdr"]["inconsistent_flow"], 1)
        self.assertEqual(stat["short"]["fields_missing"], 1)

    def test_folder_only_raw_and_legacy_are_never_complete(self):
        raw = self.root / "data" / "raw" / DAY
        raw.mkdir(parents=True)
        (raw / "set_nvdr.json").write_text(json.dumps({
            "source": "https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock",
            "fetched_at": EARLY, "header_text": "NVDR table without report date",
            "rows": [["AAA", "10\t4\t14\t6", "1"]]
        }), encoding="utf-8")
        hist = self.root / "history"
        hist.mkdir()
        (hist / (DAY + ".json")).write_text(json.dumps({
            "date": DAY, "stocks": [{"symbol": "AAA", "close": 10}]
        }), encoding="utf-8")
        self.capture("short")
        r = readiness(self.root, NOW)
        stat = r["sessions"][0]["as_retrieved"]["status_counts"]
        self.assertEqual(stat["nvdr"]["date_unverified"], 1)
        self.assertEqual(stat["price"]["missing"], 1)
        self.assertEqual(r["three_source_complete_as_retrieved"], 0)

    def test_calendar_cutoff_wrong_next_session_refused(self):
        self.calendar()
        f = self.work / "forward" / "cutoffs.csv"
        f.write_text("trade_date,decision_cutoff,source_url\n" + DAY + "," + NOW + "," + SOURCE + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            readiness(self.root, NOW)


if __name__ == "__main__":
    unittest.main()
