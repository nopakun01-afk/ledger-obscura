"""Synthetic SET-shaped XML fixtures only; never store actual market rows."""
import copy
import hashlib
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from quantlab.forward import verify_captures
from quantlab.set_export import HEADERS, NS, SOURCE, parse_set_export, prepare_set_capture, persist_set_capture
from quantlab.sheets_bridge import HEADERS as SHEET_HEADERS, validate_snapshot
from quantlab.warehouse import build

DAY = "2026-11-16"
OBS = "2026-12-17T16:00:00+07:00"
NOW = "2026-12-18T16:00:00+07:00"
M = "{" + NS["m"] + "}"
R = "{" + NS["r"] + "}"
P = "{" + NS["p"] + "}"


def fixture(path, kind, *, wrong_date=False, changed_header=False, bad_pct=False,
            duplicate=False, formula=False, blank_buy=False, bad_identity=False):
    wb = ET.Element(M + "workbook")
    sh = ET.SubElement(ET.SubElement(wb, M + "sheets"), M + "sheet",
                       {"name": "NVDR Trading by Stock" if kind == "nvdr" else "Short Sales",
                        "sheetId": "1", R + "id": "rId1"})
    rel = ET.Element(P + "Relationships")
    ET.SubElement(rel, P + "Relationship", Id="rId1", Type=NS["r"] + "/worksheet",
                  Target="worksheets/sheet1.xml")
    styles = ET.Element(M + "styleSheet")
    font = ET.SubElement(ET.SubElement(styles, M + "fonts"), M + "font")
    ET.SubElement(font, M + "color", rgb="#malformed")  # decorative style invalid in openpyxl
    xfs = ET.SubElement(styles, M + "cellXfs")
    ET.SubElement(xfs, M + "xf", numFmtId="0")
    ET.SubElement(xfs, M + "xf", numFmtId="10")
    worksheet = ET.Element(M + "worksheet")
    body = ET.SubElement(worksheet, M + "sheetData")
    rows = {k: dict(v) for k, v in HEADERS[kind].items()}
    if kind == "nvdr":
        rows[4] = {"K": "As of 17 Nov 2026" if wrong_date else "As of 16 Nov 2026"}
        if changed_header:
            rows[6]["B"] = "Value (Baht)"
        sample = {"A": "AAA", "B": None if blank_buy else 10, "C": 4, "D": 14,
                  "E": 999 if bad_identity else 6, "F": 25.5, "G": 100, "H": 40, "I": 140, "J": 60, "K": 25.5}
        rows[8] = sample
        if duplicate:
            rows[9] = dict(sample)
        rows[10 if duplicate else 9] = {"A": "Remark"}
    else:
        rows[11] = {"F": "ข้อมูลการขายชอร์ต วันที่  16 พ.ย. 2569",
                    "J": "ข้อมูลการขายชอร์ตที่ยังไม่ได้ซื้อคืน ณ วันที่  "
                         + ("17" if wrong_date else "16") + " พ.ย. 2569"}
        if changed_header:
            rows[12]["B"] = "หน่วยผิด"
        sample = {"A": "AAA", "B": 2, "C": 1, "D": 3, "E": 40.25, "F": 0.052,
                  "G": 5, "H": 7, "I": 12, "J": 0.0033}
        rows[14] = sample
        if duplicate:
            rows[15] = dict(sample)
        rows[16 if duplicate else 15] = {"A": "หมายเหตุ"}
    for i, values in sorted(rows.items()):
        row = ET.SubElement(body, M + "row", r=str(i))
        for col, value in values.items():
            if value is None:
                continue
            style = "1" if kind == "short" and i >= 14 and col in ("F", "J") and not bad_pct else "0"
            if kind == "nvdr" and bad_pct and i >= 8 and col == "F":
                style = "1"
            if type(value) in (int, float):
                c = ET.SubElement(row, M + "c", r=col + str(i), s=style)
                if formula and col == "B" and i in (8, 14):
                    ET.SubElement(c, M + "f").text = "1+1"
                ET.SubElement(c, M + "v").text = str(value)
            else:
                c = ET.SubElement(row, M + "c", r=col + str(i), s=style, t="inlineStr")
                ET.SubElement(ET.SubElement(c, M + "is"), M + "t").text = str(value)
    with zipfile.ZipFile(path, "w") as z:
        for name, elem in (("xl/workbook.xml", wb), ("xl/_rels/workbook.xml.rels", rel),
                           ("xl/styles.xml", styles), ("xl/worksheets/sheet1.xml", worksheet)):
            z.writestr(name, ET.tostring(elem, encoding="utf-8"))
    return path


class SetExportBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.orig = self.base / "originals"
        self.orig.mkdir()
        self.root = self.base / "private"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def file(self, kind="nvdr", **kwargs):
        return fixture(self.orig / (kind + ".xlsx"), kind, **kwargs)

    def prep(self, kind="nvdr", **kwargs):
        return prepare_set_capture(self.file(kind, **kwargs), kind, DAY, OBS, now=NOW)

    def snapshot(self, blank_buy=False):
        snapshot = {"schema_version": 1, "tabs": {n: [list(h)] for n, h in SHEET_HEADERS.items()}}
        for kind, tab in (("nvdr", "NVDR"), ("short", "Short_SI")):
            prep = self.prep(kind, blank_buy=blank_buy if kind == "nvdr" else False)
            cap = "fixture-" + kind
            r = prep["rows"][0]
            common = [DAY, r["symbol"], OBS, cap, "header_confirmed", "backfill_as_retrieved"]
            fields = SHEET_HEADERS[tab][6:]
            snapshot["tabs"][tab].append(common + [
                None if r.get(k) is None else float(r[k]) if k.endswith("_pct") or k == "short_value_baht" else r[k]
                for k in fields])
            snapshot["tabs"]["Capture_Log"].append([cap, kind, DAY, OBS, SOURCE[kind],
                prep["original_name"], prep["original_sha256"], 1, "header_confirmed",
                "backfill_as_retrieved", "private sample", "not original vintage"])
        return snapshot

    def test_nvdr_two_tier_header_and_invalid_decorative_styles(self):
        p = self.prep()
        self.assertEqual(p["rows"][0]["net_shares"], 6)
        self.assertEqual(p["rows"][0]["nvdr_pct"], "25.5")
        self.assertEqual(p["original_sha256"], hashlib.sha256(p["payload"]).hexdigest())

    def test_short_fraction_to_percentage_points(self):
        p = self.prep("short")
        self.assertEqual(p["rows"][0]["short_pct"], "5.200")
        self.assertEqual(p["rows"][0]["outstanding_pct"], "0.3300")
        self.assertEqual(p["rows"][0]["outstanding_shares"], 12)

    def test_header_date_mismatch(self):
        for kind in ("nvdr", "short"):
            with self.assertRaises(ValueError):
                self.prep(kind, wrong_date=True)

    def test_header_layout_drift(self):
        for kind in ("nvdr", "short"):
            with self.assertRaises(ValueError):
                self.prep(kind, changed_header=True)

    def test_percentage_format_drift_is_not_silently_rescaled(self):
        for kind in ("nvdr", "short"):
            with self.assertRaises(ValueError):
                self.prep(kind, bad_pct=True)

    def test_duplicate_formula_and_identity_fail_closed(self):
        for flag in ("duplicate", "formula", "bad_identity"):
            with self.assertRaises(ValueError):
                self.prep(**{flag: True})

    def test_future_observation_and_undated_rejected(self):
        f = self.file()
        for when in ("2026-11-15T12:00:00+07:00", "2026-12-19T00:00:00+07:00", "2026-12-17T16:00:00"):
            with self.assertRaises(ValueError):
                prepare_set_capture(f, "nvdr", DAY, when, now=NOW)

    def test_blank_never_becomes_zero(self):
        s = self.snapshot(blank_buy=True)
        plan, report = validate_snapshot(s, self.orig, now=NOW)
        self.assertIsNone(plan[0]["rows"][0]["buy_shares"])
        self.assertEqual(report["matched_flow_rows"], 2)
        s["tabs"]["NVDR"][1][6] = 0
        with self.assertRaises(ValueError):
            validate_snapshot(s, self.orig, now=NOW)

    def test_sheet_value_metadata_and_coverage_tampering(self):
        snapshot = self.snapshot()
        for col, value in ((0, "2026-11-17"), (4, "folder_only"), (6, 123)):
            s = copy.deepcopy(snapshot)
            s["tabs"]["NVDR"][1][col] = value
            with self.assertRaises(ValueError):
                validate_snapshot(s, self.orig, now=NOW)
        s = copy.deepcopy(snapshot)
        s["tabs"]["Short_SI"].pop()
        with self.assertRaises(ValueError):
            validate_snapshot(s, self.orig, now=NOW)

    def test_missing_or_changed_original_and_path_traversal(self):
        s = self.snapshot()
        bad = copy.deepcopy(s)
        bad["tabs"]["Capture_Log"][1][5] = "../nvdr.xlsx"
        with self.assertRaises(ValueError):
            validate_snapshot(bad, self.orig, now=NOW)
        bad = copy.deepcopy(s)
        bad["tabs"]["Capture_Log"][1][6] = "0" * 64
        with self.assertRaises(ValueError):
            validate_snapshot(bad, self.orig, now=NOW)
        (self.orig / "short.xlsx").unlink()
        with self.assertRaises(ValueError):
            validate_snapshot(s, self.orig, now=NOW)

    def test_duplicate_capture_same_vintage_rejected(self):
        s = self.snapshot()
        log = list(s["tabs"]["Capture_Log"][1])
        log[0] = "another-capture"
        row = list(s["tabs"]["NVDR"][1])
        row[3] = log[0]
        s["tabs"]["Capture_Log"].append(log)
        s["tabs"]["NVDR"].append(row)
        with self.assertRaises(ValueError):
            validate_snapshot(s, self.orig, now=NOW)

    def test_price_web_sample_quarantined(self):
        s = self.snapshot()
        s["tabs"]["OHLCV"].append([DAY, "AAA", OBS, "price-web", "web_row_observed",
                                  "backfill_as_retrieved", 1, 2, 1, 2, 100, None])
        s["tabs"]["Capture_Log"].append(["price-web", "price", DAY, OBS, "https://example.invalid/data",
                                        "web.json", "0" * 64, 1, "web_row_observed",
                                        "backfill_as_retrieved", "private", "not export"])
        plans, report = validate_snapshot(s, self.orig, now=NOW)
        self.assertEqual(len(plans), 2)
        self.assertEqual(report["quarantined_price_rows"], 1)
        self.assertFalse(report["backtest_ready"])

    def test_apply_preserves_original_idempotent_and_warehouse(self):
        plans, report = validate_snapshot(self.snapshot(), self.orig, now=NOW)
        self.assertEqual(report["matched_flow_rows"], 2)
        with self.assertRaises(ValueError):
            persist_set_capture(self.root, plans[0])
        self.assertFalse((self.root / "quantlab_work").exists())
        ids = [persist_set_capture(self.root, x, attest_rights=True) for x in plans]
        self.assertEqual(ids, [persist_set_capture(self.root, x, attest_rights=True) for x in plans])
        good, errors = verify_captures(self.root)
        self.assertEqual((len(good), errors), (2, []))
        target, audit = build(self.root)
        self.assertTrue(target.is_file())
        self.assertEqual(audit["observations"], 2)
        self.assertFalse(audit["backtest_ready"])
        self.assertFalse((self.root / "data.json").exists())


if __name__ == "__main__":
    unittest.main()
