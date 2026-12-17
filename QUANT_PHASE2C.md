# Quant Lab — Phase 2C.1: Data Acquisition Gate
วันที่ 17 ธันวาคม 2569 · **สถานะ: RESUMED — ทำ source discovery + pilot เบื้องต้นแล้ว; DATA GATE NOT PASSED (ยังไม่รับรอง Backtest)**

## Checkpoint
Phase 2A–2B source-only รวมใน main แล้วที่ `4a6bff1` ([PR #3](https://github.com/nopakun01-afk/ledger-obscura/pull/3)). 22 local unit tests PASS; GitHub Tests workflow PASS (run 49978181230). ไม่มีการปรับ Scanner, สูตร, LINE, production data หรือหน้าเว็บ.
Audit จริง: 3,044 observations จาก 7 raw/history files; 1,082 symbol-day keys; ครบทั้ง 3 sources = 0. `backtest_ready=false`. ไม่เริ่มการเก็บข้อมูลใหม่ใน Phase 2C ณ จุดพักนี้.

## เมื่อเจ้าของสั่ง "ทำ Phase 2C.1 ต่อ"
1. อ่าน AGENTS.md, PROTOCOL.md, QUANT_PHASE2A.md, QUANT_PHASE2B.md และตรวจ main ล่าสุด.
2. Pilot ขนาดเล็ก: ตรวจ NVDR, Short Sales, Short Interest, OHLCV, SET/sector benchmark ว่ามี historical export ที่เข้าถึงได้จริงและเงื่อนไขอนุญาตให้ใช้วิจัยอย่างไร. ตรวจวันที่เก่าสุด/วันล่าสุด, ตัวอย่างวันทำการ, field semantics, coverage, source date, เวลาเผยแพร่/observed_at, vintage, corporate actions, calendar และ instrument universe; ห้ามอ้างว่าข้อมูลย้อนหลังฟรี/ครบก่อนพิสูจน์.
3. ทำ Backfill และ Forward Collection คู่ขนานเป็นแผน (ยังไม่เปิดระบบใหม่). หากข้อมูลย้อนหลังเป็น as-retrieved หรือเวลาเผยแพร่ไม่ทราบ ให้แยก exploratory study ออกจาก tradable point-in-time backtest; ไม่เติม missing เป็น 0 และไม่ใช้ future revision.
4. สรุป matrix แหล่งข้อมูล/สิทธิ์/ความครบถ้วน/ข้อจำกัด/ต้นทุนก่อนดึงปริมาณมาก. เป้าหมาย data gate: อย่างน้อย 6 เดือนตาม PROTOCOL.md พร้อม calendar/universe ที่เชื่อถือได้, exact-date joins และราคาสำหรับ next-session entry, benchmark และต้นทุนซื้อขาย. หากไม่ผ่านให้รายงาน gap และวางแผนสะสมข้อมูลแบบ forward ไม่สรุป Edge.
5. หลังพิสูจน์ feasibility แล้ว ค่อยเสนอการทำ ingestion อัตโนมัติและ event study Phase 2C ถัดไป; ห้าม backfill ทั้งตลาดหรือทำ backtest เต็มรูปแบบจนผ่าน gate/ได้คำสั่งต่อ.
6. จำกัดงานให้เล็กเพื่อประหยัด usage; ไม่ใช้บริการเสียเงิน, ไม่ขอ credential ใน chat, ไม่ให้เจ้าของ logout/login/reset password ซ้ำ หากสิทธิ์ไม่พอให้แจ้ง blocker. ไม่เปลี่ยน workflow/Scanner/LINE/สูตรหรือไฟล์ข้อมูล production; ไม่ commit/publish private exports/DB. เขียนบันทึก README ข้อ 12, AGENTS.md และ phase MD ทุกครั้ง.

## ผลงาน checkpoint
เอกสาร L0 เท่านั้น; ไม่ได้รันทดสอบใหม่หรือดึงข้อมูลใหม่ เพราะไม่มีการเปลี่ยนโค้ด. ระบบเดิมทำงานตามปกติ. 


## Update — 17 ธ.ค. 2569 · ChatGPT/Codex · L0 (เอกสารการวิจัย)
เจ้าของสั่งให้ดำเนิน Phase 2C.1 ต่อหลังพักงาน. ตรวจ GitHub main snapshot `4a0546e` และหน้าเว็บ/เอกสารทางการ SET. ยังไม่ซื้อข้อมูล ไม่ลงทะเบียน API ไม่ขอ credential ไม่ทำ bulk acquisition. ข้อมูลผลตรวจด้านล่างเป็น metadata/aggregate เท่านั้น ไม่บันทึกแถวข้อมูลตลาดใหม่ใน GitHub.

### 1. Source feasibility matrix (ตรวจ 17 ธ.ค. 2569)

| Required source | ช่องทาง / ช่วงเวลาที่แหล่งระบุ | สิ่งที่ยืนยันได้จริง | Gap / สิทธิ์ / ต้นทุน |
|---|---|---|---|
| NVDR Trading | [SET Trading by Stock](https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock); [Historical catalogue](https://www.set.or.th/en/services/connectivity-and-data/data/data-request) ระบุบริการตั้งแต่ 2 ม.ค. 2003 | เปิดหน้าจริงผ่าน browser โดยไม่ login; มีตัวเลือกวันที่, Export Excel, รายงาน As of 15 Dec 2026, 477 รายการ. แยก volume/value; buy/sell/total/net และ % เทียบ underlying volume. | ยืนยัน access สำหรับหน้าวันตัวอย่าง ไม่ใช่การทดสอบ Excel หรือ archive 6 เดือน; วันเก่าสุดที่เปิดจากหน้า public ยังไม่ทราบ. สิทธิ์ automate / redistribute ยังไม่ยืนยัน. |
| Short Sales | [SET Short Sales](https://www.set.or.th/en/market/statistics/short-sales/total-short-sales); catalogue ระบุบริการตั้งแต่ 27 ก.พ. 2004 | หน้า public ระบุย้อนหลัง 6 เดือนและ Export Excel; header ของ raw repo 14/15 ธ.ค. ระบุ trade date ชัด. แยก Local/NVDR/Total; shares, baht, % turnover. | ยังไม่ทดสอบ export 3 วัน/วันเก่าสุด และไม่รับรอง coverage ทั้งตลาด. ต้องตรวจ exclusion/eligible universe. |
| Short Interest (Outstanding Short Positions) | หน้าเดียวกับ Short Sales; [SET Short/NVDR API specification V1.1](https://media.set.or.th/set/Documents/2024/Jul/14_1_SMART_Marketplace_Short_Sales_NVDR_Specification.pdf) | เป็นจำนวนหุ้นคงค้าง ไม่ใช่ปริมาณชอร์ตของวัน; API documentation ระบุผล daily และข้อมูล outstanding ย้อน 30 วันทำการ. | สมาชิกแก้ไขรายงานได้ตามการแจ้งซื้อคืน/เงื่อนไขอายุรายการ; historical retrieval ไม่ใช่ first publication. ต้องเก็บทุก vintage. API เป็น subscription ต้องใช้ key; ไม่ได้สมัคร. |
| OHLCV | [PTT Historical Trading](https://www.set.or.th/en/market/product/stock/quote/PTT/historical-trading) ระบุ 6 เดือน; [EOD](https://www.set.or.th/en/services/connectivity-and-data/data/end-of-day) | หน้า public ระบุ Date, O/H/L/C, volume และ value; price เฉพาะ auto matching แต่ volume รวม trading methods. | Text retrieval ไม่ได้แถวจริง; ยังไม่ยืนยัน historical exports หรือทั้ง universe, adjusted prices/dividends/splits/delisted. Legacy history มีเพียง close ไม่ใช่ OHLCV. |
| SET / sector benchmarks | [Historical catalogue](https://www.set.or.th/en/services/connectivity-and-data/data/data-request) ระบุ index/industry/sector statistics ตั้งแต่ 30 เม.ย. 1975 และ TRI ตั้งแต่ 2 ม.ค. 2002; [EOD](https://www.set.or.th/en/services/connectivity-and-data/data/end-of-day) | มี product/service official; เลือก price index หรือ total return index ให้สอดคล้องกับ return definition. | ยังไม่มี historical series ที่ validate แล้ว; ไม่อ้างว่าฟรี. ต้องมี next-session entry/exit และ benchmark dates ตรงกัน. |
| Trading calendar | [SET holidays 2026](https://www.set.or.th/en/about/event-calendar/holiday?year=2026) | Official holiday list/การแก้ไข; 16 ธ.ค. 2026 เป็นวันหยุดเพิ่มเติมตามประกาศ 19 พ.ย. 2026. | ต้อง version calendar และจับคู่ session dates จริง; ยังไม่ได้สร้าง verified calendar.csv. ไม่ใช้ weekdays อย่างเดียว. |
| Instrument master + corporate actions | [Reference data](https://www.set.or.th/app/online-data/reference-data?lang=en), historical catalogue | มี profile และ corporate action product; catalogue ระบุ corporate action ตั้งแต่ปี 1990. | ไม่ได้ subscription; ยังไม่มี effective-dated instrument master, sector history, delisting/rename/split/dividend data. Current list ไม่ใช่ historical universe. |

**สิทธิ์และต้นทุน:** [SET Terms §1.3](https://www.set.or.th/en/terms-and-conditions) จำกัดการใช้งานทั่วไปเป็นส่วนตัว/ไม่เชิงพาณิชย์ และการเผยแพร่ต่อ/ส่งต่อข้อมูลต้องตรวจสิทธิ์และขออนุญาตเมื่อจำเป็น. ช่องทาง [Short/NVDR API](https://www.set.or.th/app/online-data/short-sales-nvdr) แยก internal use กับ redistribution และต้องติดต่อ SET เรื่องราคา; [Historical Data Request](https://www.set.or.th/en/services/connectivity-and-data/data/historical) เป็นบริการภายในแบบมีค่าใช้จ่าย (ตัวอย่างค่าบริการ EOD securities data USD 400 ต่อข้อมูล 1 ปี ไม่ใช่ราคา NVDR/Short bundle). ไม่ถือว่าปุ่ม Export อนุญาต bulk scrape/API หรือเผยแพร่ผ่าน Ledger Obscura/LINE. **ไม่ใช้บริการเสียเงินใน Phase นี้** และไม่ดึง records เพิ่มปริมาณมาก. สิทธิ์สำหรับ private research/forward storage และการเผยแพร่ผล aggregate ต้องประเมินแยกกันก่อนเปิดใช้งานใด ๆ.

### 2. Pilot metadata: 3 sessions จาก snapshot จริง (read-only)
ตรวจ 7 ไฟล์จาก GitHub ที่ pin ด้วย commit `4a0546e0db9c74d91da658bfe14ad94d1f8bf1a8` (ยืนยัน file SHAs ตรงกับ snapshot ที่อ่าน). จำนวน rows และ exact symbol intersection โดยไม่นับ missing เป็น 0; ไม่มีการเปลี่ยน evidence หรือไฟล์.

| Trade date label | NVDR raw | Short/SI raw | legacy history stocks | ชื่อย่อตรงกัน NVDR ∩ Short ∩ legacy | ครบแบบ date+core+vintage |
|---|---:|---:|---:|---:|---:|
| 2026-12-11 | ไม่มีไฟล์ | ไม่มีไฟล์ | 536 | 0 | 0 |
| 2026-12-14 | 475 | 237 | 539 | 173 | 0 |
| 2026-12-15 | 477 | 237 | 543 | 171 | 0 |
| รวม observations แยกชนิด | 952 | 474 | 1,618 | 344 candidate keys | 0 |

- รวม 3,044 observations; ไม่รวม live page เป็น observations ใหม่. Intersection เป็นเพียง key ตาม folder/report label (ยังไม่ใช่ data gate).
- 14 ธ.ค. raw ทั้งสองชุดถูกดึง 15 ธ.ค. 18:34:19 +07:00; 15 ธ.ค. ถูกดึง 17 ธ.ค. 15:26:16 +07:00. ทั้งสองหลังเวลาเปิด session ถัดไป (16 ธ.ค. วันหยุด). เป็น latest captured vintages; ไม่ใช้ย้อนเวลาในการเข้า position ที่ next open.
- NVDR raw header เก็บเฉพาะ table/pagination ไม่เก็บ As of date; แม้ browser ครั้งนี้เห็น report date 15 ธ.ค. และ 477 รายการตรงกับ snapshot label ก็ **ห้ามยกระดับ raw เดิมย้อนหลัง** เป็น verified. Short headers ระบุทั้ง trading date และ outstanding date ตรง 14/15 ธ.ค.; ไม่พิสูจน์ว่า value ไม่ถูก revised.
- Legacy history มี symbol, flow fields, close, tags แต่ไม่มี OHLCV เต็มและราคาไม่มี observed_at/date evidence ที่ Phase 2B ต้องการ. ไม่มี verified calendar/master/benchmark/corporate actions ใน repo.
- [API specification](https://media.set.or.th/set/Documents/2024/Jul/14_1_SMART_Marketplace_Short_Sales_NVDR_Specification.pdf) กล่าวถึง availability 04:00 BKK วันถัดไปสำหรับสมาชิก; เวลานี้ **ไม่ใช่** หลักฐานว่า public website หรือ raw snapshot เผยแพร่ครั้งแรกเวลาเดียวกัน. actual observed_at ต้องบันทึกตามเวลาที่เก็บจริง.
- สรุป pilot: ยืนยันหน้ารายงาน NVDR แบบ interactive 1 วัน, ตรวจ 3 session labels ใน repo, ตรวจ official service catalogue/terms/calendar. **ยังไม่ได้ download/parse Excel ตัวอย่างสามวันจริง**; access/retention/redistribution, 6-month earliest coverage และ benchmark/universe ยังไม่ผ่าน. ไม่สรุปว่าดึงย้อนหลังฟรีครบได้.

### 3. Data acquisition decision — Backfill และ Forward Collection (แผน ยังไม่เปิด)
| Track | Safe next step | Acceptance |
|---|---|---|
| Backfill (exploratory only จนพิสูจน์ original vintage) | ทดสอบ manual export ขนาดเล็กจากช่องทางที่อนุญาต: 3 sessions (ล่าสุด, กลางช่วง, ใกล้ 6 เดือน), NVDR volume + short/SI + OHLCV PTT/ตัวอย่าง, benchmark. เก็บไฟล์เดิม private; stage โดย mapping และ actual retrieved_at. | date/columns/units/hash/จำนวน rows/coverage ผ่าน; source authorization ชัด; ไม่ backdate observed_at, ไม่แปลง dash เป็น zero หาก semantics ไม่ชัด; ติด label as-retrieved/revised. |
| Forward collection (point-in-time) | ออกแบบ explicit report-date capture (เก็บส่วน As of + ตาราง), ปฏิทิน/ID/sector และ full OHLCV/benchmark; validate source date ก่อนรับ; เก็บ immutable vintage ใน private storage โดยใช้ Phase 2B archive + actual observed_at. ไม่แตะ production scanner/workflow. | ทุก session มี evidence, timestamp timezone, original source URL/hash, exact join, missing report; เก็บวันซ้ำเป็น revision; ไม่เรียกว่า ณ เวลาเปิดหาก capture หลัง open. ทดสอบตัวอย่างและสิทธิ์ก่อน schedule. |
| Data gate | สะสม ≥ 6 เดือนของ verified sessions + historical universe, corporate actions, benchmark, costs, next-open entry และ no-lookahead. | ประเมิน coverage ตามวัน/สัญลักษณ์/ประเภทหลักทรัพย์; ใช้ PROTOCOL.md §4; ไม่อนุญาต Edge/backtest production จนผ่าน. |

### 4. Handoff / phase boundary
- **Phase 2C.1 = source feasibility/pilot initial research done, acquisition gate BLOCKED / not passed** (ไม่ใช่ PAUSED และไม่ใช่ backtest complete). ขอบเขต pilot ถูกจำกัดตามสิทธิ์/ข้อมูลและต้นทุน; ต้องทำ manual authorized 3-date exports ต่อเมื่อแหล่งได้รับอนุญาตจริง. ค่า `backtest_ready=false` ยังคงเดิม.
- **Phase 2C.2 (ข้อเสนอ next scope)**: เตรียม isolated private forward-capture/readiness CLI + validation tests (ไม่เชื่อม production, ไม่ตั้ง schedule, ไม่ auto-fetch SET โดยยังไม่มีสิทธิ์); ใช้ fixture และ existing authorized inputs ก่อน. เลือก export route ที่พิสูจน์แล้วและ run small manual pilot. ห้าม bulk backfill หรือ event-study ผลจริงจน data gate ผ่าน. งานเปลี่ยน scanner/LINE/workflow/formula ต้องดำเนินตาม PROTOCOL.md แยกต่างหาก.
- ผลทดสอบรอบนี้: source/metadata inspection เท่านั้น, 7 files checked; 3 dry symbol-date intersections; ไม่มีการแก้โค้ดจึงไม่อ้างผล test ใหม่. เปลี่ยนเฉพาะ QUANT_PHASE2C.md, AGENTS.md, README.md; ไม่เปลี่ยนไฟล์สาธารณะ, production system หรือใช้บริการเสียเงิน.


## Phase 2C.2 — Private Forward Capture & Readiness (17 ธ.ค. 2569 · ChatGPT/Codex)
**L2 research preparation (source-only; ไม่เชื่อม production)**. เจ้าของอนุมัติเริ่ม Phase 2C.2 หลัง source discovery. Data acquisition gate ของ Phase 2C.1 ยังไม่ผ่าน. ไม่เปิด automated collection, ไม่ดึงข้อมูลจาก SET/Yahoo/API, ไม่สมัครบริการ, ไม่ลง schedule, ไม่ทำ event study และไม่เปลี่ยน Scanner/LINE/สูตร/web/production data/workflow.

### สิ่งที่สร้าง
- `quantlab/forward.py` CLI สองคำสั่ง: `capture` สำหรับไฟล์ CSV/XLSX ที่ผู้ใช้มีสิทธิ์เก็บ/ใช้เป็น private research (XLSX ใช้ optional openpyxl ตาม Phase 2A), `readiness` สำหรับวัด candidate coverage จาก existing staging/raw observations โดยไม่รับรอง readiness.
- Capture ต้องระบุ report date, actual retrieval timestamp พร้อม timezone, source HTTPS landing URL (ไม่เก็บ query/credential), mapping ของ fields, attest date และ attest private rights. รองรับ date-column เพื่อเทียบวันที่ในทุกแถวกับ report-date; ถ้าไม่มี ต้องตรวจ header ด้วยตนเองก่อน attest. ปฏิเสธ future timestamp, report date หลัง retrieval, วันที่ใน row ไม่ตรง, duplicate/invalid fields. หนึ่ง export ต่อหนึ่ง session; ไม่เติม '-' เป็น 0.
- เก็บ frozen original + canonical import ใน `quantlab_work/` เท่านั้น; SHA-256 original/import/manifest, actual timezone timestamp, source/mapping/attestation. Manifest เขียนท้ายสุด เป็น completion marker; เก็บ revision ด้วย retrieval timestamp ใหม่ ไม่ overwrite vintage เดิม; repeated identical capture idempotent. หากไฟล์ขาด/เสียหรือ manifest/hash ไม่ตรง diagnostic invalid และไม่สรุป completeness. ไม่ยืนยันเวลาประกาศครั้งแรกจาก retrieval timestamp.
- Readiness joins exact date/symbol แยก latest as-retrieved ณ as-of และ latest ก่อน decision cutoff (strictly earlier; ไม่ใช้ revision ภายหลังหรือ fallback vintage เก่าเมื่ออันใหม่ขาด). ตรวจ NVDR buy/sell/total/net identity, short/SI shares, valid full OHLCV/positive volume; legacy close และ folder-only date ไม่ผ่าน. แสดง missing/core gaps ต่อ session รวม session ไม่มี records จาก calendar. Candidate symbol union ไม่ใช่ actual historical universe coverage. `backtest_ready=false` เสมอใน prototype.
- Optional user-supplied `quantlab_work/calendar.csv` (exchange sessions) + `quantlab_work/forward/cutoffs.csv` (conservative deadline ก่อน next-session entry). ไม่มีการเดา weekday/open time; ต้องมี official source และ cutoff date ตรง session ถัดไปที่ปฏิทินระบุ. ไม่มี cutoff = ไม่อ้าง PIT timing. การ attest ไม่ใช่ independent verification.
- `quantlab/tests/test_forward.py` 13 synthetic tests; `tests/test_quantlab_research.py` เชื่อม Phase 2A/2B/2C unit tests รวม 35 cases เข้า existing CI โดยไม่แก้ workflow. Tests ผ่านก่อน merge ตาม PR checks. Fixtures ไม่มีข้อมูลตลาดจริง.

### วิธีใช้เมื่อมีไฟล์ที่อนุญาตให้เก็บ
ตัวอย่าง command เท่านั้น (ชื่อ column/date/source ต้องตรวจตาม report จริง; example.invalid และวันเวลาในตัวอย่างไม่ใช่ข้อมูลจริง ห้ามนำไป attest):
```sh
python -m quantlab.forward capture authorized.csv --kind nvdr --source https://example.invalid/report --report-date 2026-06-01 --observed-at 2026-06-01T18:00:00+07:00 --field symbol=Symbol --field buy_shares=Buy --field sell_shares=Sell --field total_shares=Total --field net_shares=Net --attest-date --attest-rights
python -m quantlab.forward readiness --as-of 2026-06-03T12:00:00+07:00 --write-report
python -m quantlab.warehouse build
python -m unittest discover -s quantlab/tests -v
```
สำหรับ short ต้องมี mapping symbol, short_shares, outstanding_shares; price ต้องมี symbol, open, high, low, close, volume. ใช้ `--date-column` เมื่อตารางมีวันที่; capture จะตรวจทุก row กับ report-date. ใช้ timestamp ณ การได้ไฟล์จริง แม้ย้อนหลังหลายเดือน; ไม่ backdate ให้ตรง session. ห้ามวาง private input ใน repo public หรือ Git history. Readiness ปกติพิมพ์ JSON ไม่เขียนอะไร; `--write-report` เขียน private `quantlab_work/forward/readiness.json`. สำหรับ Phase 2B ใช้ private warehouse build หลัง capture; no production scanner.
`calendar.csv` header: `trade_date`; `cutoffs.csv` header: `trade_date,decision_cutoff,source_url`. ใส่ session dates จริงรวม next session; cutoff เป็น timezone-aware deadline ก่อน auction/entry จากหลักฐานที่ตรวจแล้ว. ไม่มี data rows ตัวอย่างเพื่อไม่ให้เผลอใช้เป็นจริง.

### สถานะและ next
- Source-only implementation; ไม่ได้เริ่มเก็บ live market data หรือเผยแพร่ backtest. ไม่มีการเปลี่ยน production.
- ขั้นถัดไป: พิสูจน์สิทธิ์/ตัวอย่าง export 3 sessions จริงและรัน private capture/readiness ขนาดเล็ก พร้อม calendar/cutoffs/master/benchmark ที่ได้รับอนุญาต; ยังไม่ดึงทั้งตลาดหรือตั้ง schedule. เมื่อผ่าน feasibility จึงออกแบบ private forward collection แบบอัตโนมัติ (ต้องมีช่องทางและสิทธิ์) และครบ 6 เดือนก่อน event-study ตาม PROTOCOL.md.

### Integration verified — 17 ธ.ค. 2569
Phase 2C.2 source-only merge เข้า `main` แล้วที่ `78f296211db58e0157dfca072d342a83fc9ffacd` ([PR #4](https://github.com/nopakun01-afk/ledger-obscura/pull/4)). [GitHub Tests run 50018117996](https://github.com/nopakun01-afk/ledger-obscura/actions/runs/50018117996) PASS: 10 pytest checks (research wrapper รวม 35 Phase 2A/2B/2C unit tests: 22 เดิม + 13 ใหม่; 3 regression รวม LINE text; 6 web smoke). ตรวจว่า main มี source ตรงกับ commit ที่ทดสอบแล้ว. ไม่ได้รัน production scanner/ส่ง LINE หรือนำ market inputs ใหม่เข้าระบบ. Phase 2C.2 implementation = COMPLETE (source-only); data acquisition gate = NOT PASSED. Next: authorized 3-date pilot และ private inputs ตามรายการด้านบนก่อน schedule/event study.


## Phase 2C.2 follow-up — Google Sheets private staging (17 ธ.ค. 2569)
เจ้าของเลือกเดิน Backfill และ Forward Collection คู่ขนาน โดยใช้ private Google Sheets เป็น staging/control layer ก่อนเข้า Quant Lab. สร้าง native spreadsheet ใน My Drive/ChatGPT แล้ว ตรวจสิทธิ์ owner-only (ไม่แชร์ public) และ readback 8 tabs / header / summary formula จาก Google Sheets connector สำเร็จ. ไม่บันทึก private Sheet ID/URL หรือ credentials ใน public repository.

| Tab | Header (row 5 unless Overview) / purpose |
|---|---|
| Overview | สรุป metadata จาก snapshot ที่ตรวจแล้ว (3,044 observations, 0 validated complete keys); source links/plan. ไม่ใช่ข้อมูลราคาหุ้นจริงที่นำเข้าใหม่ |
| NVDR | trade_date, symbol, observed_at, capture_id, date_evidence, track, buy_shares, sell_shares, total_shares, net_shares, nvdr_pct |
| Short_SI | trade_date, symbol, observed_at, capture_id, date_evidence, track, short_shares, outstanding_shares, optional split/value/pct fields |
| OHLCV | trade_date, symbol, observed_at, capture_id, date_evidence, track, open, high, low, close, volume, adjusted_close |
| Benchmark | trade_date, benchmark_id, observed_at, capture_id, date_evidence, track, OHLC/index_type |
| Calendar | trade_date, next_session, decision_cutoff, observed_at, source_url, date_evidence |
| Instrument | symbol, instrument_id, security_type, sector, valid_from, valid_to, observed_at, source_url |
| Capture_Log | capture_id, kind, report_date, observed_at, source_url, original_file, original_sha256, row_count, date_evidence, track, rights_attested, status |

Raw input tabs intentionally empty; ไม่ได้ import market rows, ไม่เปิด auto download หรือ schedule. Data from SET public page: NVDR date selector + Excel Export; Short/SI public page ระบุย้อนหลัง 6 เดือน + Excel Export. ตรวจเงื่อนไข [SET Terms §1.3](https://www.set.or.th/th/terms-and-conditions): การใช้ส่วนตัวและการเผยแพร่ต่อเป็นคนละขอบเขต; ต้องยืนยันสิทธิ์ automated retrieval/storage และ publication ก่อนใช้งานจริง. ไม่ใช้ public share link เป็น data API; หากต้อง automation ให้ใช้ private read-only Sheets API/authorized service identity โดยไม่ commit credentials และเฉพาะ source ที่มีสิทธิ์. ใช้ capture_id อ้างกลับไป Capture_Log และไฟล์เดิมที่ checksum ตรง; Google Sheet ที่แก้ไขได้ไม่ทดแทน immutable archive. Join ด้วย trade_date + symbol/instrument ID + observed_at as-of, ไม่ใช้ row order. 

Next: manual pilot 3 report dates แล้วตรวจ headers/units/source date/checksum/rights; preserve original exports privately, stage via forward capture CLI and populate Sheet with matching capture manifest + actual observations. Forward collection ในทางเดียวกัน append vintages ไม่ overwrite; เมื่อทดสอบและสิทธิ์ผ่าน ค่อยทำ isolated Sheets-to-warehouse importer และ schedule (ไม่แตะ production). Google Sheet เป็น staging ไม่ใช่ proof of data access/backtest-ready. L0 documentation only + private Sheet creation; no production changes.


## Actual 3-date private pilot — 17 ธ.ค. 2569 (ChatGPT/Codex)
ดำเนิน small manual export pilot จากหน้า SET จริงโดยไม่ login/ไม่สมัคร/ไม่ซื้อ/ไม่ auto-scrape แล้ว และนำ sample ลง private Google Sheet เดิมที่ owner-only (ไม่ share; ไม่ใส่ Sheet ID, credential หรือ raw values ใน public repo). ข้อค้นพบสำคัญ: NVDR public date picker ณ เวลาทดสอบอนุญาตเลือกตั้งแต่ **16 พ.ย. ถึง 15 ธ.ค. 2026** (วันที่ก่อน 16 พ.ย. disabled, เดือนก่อน พ.ย. grey, 16 ธ.ค. holiday). จึง **ไม่สามารถ backfill 6 เดือนจากหน้านี้ตาม UI ที่ทดสอบ**; ไม่เหมารวมว่า official historical service หรือ source อื่นไม่มีข้อมูล. Short/SI หน้ารายงานระบุย้อนหลัง 6 เดือนและเลือกสามวันตรงกันได้.

| Report date | NVDR rows | Short/SI rows | Exact symbol intersections (candidate) | NVDR complete flow identity | Short/SI complete core |
|---|---:|---:|---:|---:|---:|
| 2026-11-16 | 477 | 239 | 176 | 291 | 133 |
| 2026-11-30 | 475 | 232 | 174 | 295 | 124 |
| 2026-12-15 | 477 | 237 | 171 | 276 | 129 |
| Total | 1,429 | 708 | 521 | 862 | 386 |

- 6 original XLSX exports saved on user's Downloads; all report dates verified from workbook (NVDR row 4 "As of"; Short/SI trading+outstanding dates in row 11); no duplicated symbols. Captured 17 ธ.ค. 2026 16:32–16:35 BKK, all as-retrieved AFTER trade dates and outside contemporaneous next-entry deadlines. SHA-256 and actual retrieval timestamps stored in owner-only Capture_Log; no backdating. No automated/public rights claim.
- Direct openpyxl read of SET NVDR export failed on invalid XLSX stylesheet color (aRGB); read-only OOXML data extraction succeeded without modifying original. NVDR header has two tiers (volume/share vs value/baht) rows 6–7; data begins row 8; pct stored in percentage points (ordinary numeric format). Short/SI headers rows 11–13; rows start 14; percentages are Excel fraction with percent format (multiply by 100 for canonical percentage points). **Do not map duplicate Buy/Sell headers blindly.** Blank cells preserved as missing, not assumed zero. Next engineering step: robust SET export adapter with fixture tests for these actual layout/format constraints, preserving checksum of original (never "repair" original).
- Private staging populated 1,429 NVDR + 708 Short/SI observations = 2,137 flow rows. Verified entire imported blocks and 6 capture log rows by native connector readback: zero cell mismatches. Source file hashes, retrieval time, capture IDs and labels preserved. Overview records counts.
- OHLCV public historical page for PTT has real values on all 3 dates; captured only three visible rows as private web observation (not official Excel export; date_evidence=`web_row_observed`, checksum of inspection snapshot, actual time 17 ธ.ค. 16:41 BKK). Exact symbol/date PTT candidate joins 3/3 with full flow/short fields, but all late retrieval; no eligible original-vintage next-open backtest and price observation does not pass export/header evidence contract. Verified readback 3 price rows; Capture_Log 9 entries total.
- Data gate remains **NOT PASSED**. NVDR historical gap is now concrete: public UI ~one month, not enough for 6 months. Need seek authorized historical source for remaining months or accumulate verified forward vintages now. Short/SI revision risk, full OHLCV/benchmark universe/corporate actions/calendar still require validation. User-selected Sheets staging is working but no automated data refresh, Sheets-to-warehouse adapter, schedule or production changes.
- Next recommended scope: implement isolated SET XLSX parse adapter and private Sheets-to-warehouse import requiring original checksum/observed_at/date evidence; continue verified forward capture and explore authorized longer NVDR history. Only aggregate metadata committed. No production tests rerun (L0 docs only); prior 35 research unit tests and regression/smoke green as noted above.


## Phase 2C.3 — SET Export Adapter & Private Sheets Bridge (17 ธ.ค. 2569 · ChatGPT/Codex)
**L2 isolated research preparation; source-only, ไม่เปลี่ยน production.** Owner สั่งทำต่อจาก actual 3-date pilot. ไม่มี automated SET/API acquisition, ไม่สร้าง service account, ไม่แชร์ Google Sheet, ไม่ลง schedule, ไม่แตะ scanner/LINE/formula/config/workflow/web/production data. สิทธิ์ automate/redistribution ยังต้องพิสูจน์.

### Implementation
- `quantlab/set_export.py`: read-only bounded ZIP/OOXML adapter สำหรับรูปแบบ NVDR/Short Sales XLSX ที่ตรวจใน pilot. ตรวจก่อนอ่าน: workbook/sheet/relationship, exact two-tier headers, symbol/duplicate, report date จาก As of หรือทั้ง trading/outstanding report headers, explicit units and percent formats, footer boundary, numeric/flow validity. อ่าน shared/inline strings และ XML ตัวเลขโดยไม่ repair decorative styles; ปฏิเสธ formula/invalid style or ambiguous layout; preserved blank vs measured zero. NVDR volume/share columns ไม่สับสน value/baht; Short/SI fraction % แปลงเป็น canonical percentage points.
- `quantlab/sheets_bridge.py`: local snapshot JSON contract (read-only native Sheets connector values หรือ authorized export; no network credentials embedded). ระบุ schema_version=1, tabs NVDR/Short_SI/OHLCV/Capture_Log, header row 5/column B ตาม staging schema; capture_id จาก Sheet อ้าง Capture_Log. ตรวจ exact metadata, source URL, date, actual observed_at, original basename/hash, unique symbol/count/vintage และทุกตัวเลขกับ **ต้นฉบับ**. Comparisons tolerate tiny spreadsheet decimal serialization only; persisted values come from XLSX, not editable Sheet. Empty vs zero/duplicated/edited/missing data/unknown capture fail closed before writes. Price rows (รวม web observations) quarantine จนมี original price-export adapter.
- Default bridge check = read-only; `--apply --attest-rights` ต้องยืนยัน private use/retention แยกจาก editable Sheet cell. เก็บ original bytes + canonical Phase 2A import + Phase 2C2 SHA-256 manifest ใน `quantlab_work` เท่านั้น; capture idempotent, actual retrieval timestamps normalized to UTC. Optional `--build-warehouse` rebuilds existing Phase 2B private SQLite; original first publication not certified. Canonical imports label export_attested หลังตรวจ explicit date header; do not promote late observed_at to original historical vintage.
- `quantlab/tests/test_set_bridge.py`: 13 synthetic tests; includes malformed decorative style fixture, two-tier layout, percentages, dates, missing zero, identity/duplicate/formula, hash/path/Sheet mutation, no-write without rights, quarantine, idempotent/warehouse build. Research CI wrapper minimum now 48 tests (35 prior + 13 new); no changed workflow.

### Actual validation
Read native private Sheet (owner-only permission verified again) via connector; scoped rows B5 onward snapshot kept in private local `quantlab_work` only. Reconciled to 6 original XLSX files already downloaded in previous pilot. Dry-run matched all 2,137 rows (1,429 NVDR + 708 short); no Sheet/original mismatch, 3 PTT web-only price rows quarantined. Applied only previously obtained private research pilot to isolated local warehouse; 2,137 observations, 6 verified capture manifests, no input/manifest errors. Repeat apply + build: still 2,137 observations and 6 manifests (idempotent). `backtest_ready=false`, 0 three-source complete keys, missing verified calendar/decision cutoffs, price export and benchmark. Source rows observed 17 Dec later than relevant next entry; no claim of point-in-time edge. No raw market records, workbook IDs, local DB/exports/snapshot or secrets committed. Local research suite **48 PASS** using short Windows TEMP path (long sandbox TEMP path hit Windows path limit; no production code modified for this).

### Usage (private local checkout, no direct Google authentication integration)
A trusted connector/export step reads native Sheet values for each tab starting at B5, keeps the header as first row, converts to JSON:
```json
{"schema_version":1,"tabs":{"NVDR":[["...exact headers..."]],"Short_SI":[["..."]],"OHLCV":[["..."]],"Capture_Log":[["..."]]}}
```
Placeholder only: actual headers must match staging schema exactly; save snapshot in private `quantlab_work`, do not include Sheet ID or credentials in source files. The corresponding original authorized files must be present in a private directory.

```sh
python -m quantlab.set_export authorized.xlsx --kind nvdr --report-date 2026-11-16 --observed-at 2026-12-17T16:33:55+07:00
python -m quantlab.sheets_bridge quantlab_work/sheet_snapshot.json --originals-dir /path/to/private/originals
# Only after checking right to retain/use the data privately:
python -m quantlab.sheets_bridge quantlab_work/sheet_snapshot.json --originals-dir /path/to/private/originals --apply --attest-rights --build-warehouse
python -m quantlab.forward readiness --as-of "<actual timezone-aware cutoff>"
python -m unittest discover -s quantlab/tests -v
```
These are shell command examples; observed_at must match actual retrieval, not the example unless that is the actual report capture.

### Next milestone (proposed Phase 2C.4)
Continue licensed forward collection and backfill in parallel: public NVDR UI earlier pilot approx one month only; confirm longer authorized historical source and explicit rights for automation; no bypass of public date selector. Design private ingestion schedule only with authorized source and durable private archive/credentials. Add authorized full-market OHLCV export/benchmark adapter/master/CA/calendar; collect actual PIT vintages/coverage and validate minimum 6 months before real event study. No new signals before PROTOCOL.md.

### Integration verified — 17 ธ.ค. 2569
Phase 2C.3 source-only merge เข้า main สำเร็จที่ `ff8f0e2179e6a991a0801feabc2599bff4e1efed` ([PR #5](https://github.com/nopakun01-afk/ledger-obscura/pull/5)). [GitHub Tests run 50025627006](https://github.com/nopakun01-afk/ledger-obscura/actions/runs/50025627006) PASS: 10 pytest checks including underlying research suite 48 unit cases (35 + 13), 3 regression including LINE text and 6 web smoke. Main source checked byte-equivalent to tested code. Local actual 2,137 original-matched private warehouse records / 6 verified captures, repeat idempotent; 3 price web observations quarantined. Phase 2C.3 implementation COMPLETE (offline connection tested), automated acquisition and backtest gate NOT PASSED. Next Phase 2C.4 as described; no production scanner run or LINE messages.

## Checkpoint — PAUSED (17 ธ.ค. 2569)
เจ้าของขอพักงานไว้และจะกลับมาทำต่อวันศุกร์ 18 ธ.ค. 2569; **Phase 2C.4 = PAUSED / NOT STARTED** จนกว่าจะได้รับคำสั่งต่อ. Phase 2C.3 = COMPLETE, merged main `ff8f0e2`, PR #5, 48 research unit tests + 10 pytest checks PASS. Private Sheet → original verified → SQLite pilot: 2,137 observations, 6 manifests, idempotent, 3 PTT web price samples quarantined. Data gate NOT PASSED; public NVDR UI ย้อน ~1 เดือนตาม pilot. No automated acquisition or schedule activated, no new data purchased, no scanner/LINE/website change.

### Resume checklist — Phase 2C.4
1. อ่าน AGENTS.md, PROTOCOL.md และ checkpoint นี้; ตรวจ main ล่าสุด ไม่ apply Phase 2C.3 ซ้ำ.
2. เดิน Backfill และ Forward Collection คู่ขนาน: พิสูจน์ช่องทางที่อนุญาตให้ดึง/เก็บ NVDR ยาวกว่า ~1 เดือน; Short/SI หน้าเว็บมีช่วงย้อนหลัง 6 เดือนแต่ต้องเก็บ revision/vintage. ไม่จ่ายเงิน, ไม่ใช้ public share link, ไม่ฝ่าขอบเขต date picker, ไม่ถาม password/token ใน chat.
3. วาง private forward capture และ schedule เมื่อสิทธิ์แหล่งข้อมูลและ private storage ชัดเจน; archive original + report date + actual observed_at + checksum; แยก from production scanner. ทดสอบ small authorized sample ก่อน bulk.
4. เพิ่ม authorized OHLCV/benchmark, instrument master/corporate actions, calendar/cutoffs; ตรวจ point-in-time coverage ≥6 เดือนตาม PROTOCOL.md. ไม่สรุป Edge/ผล backtest จนผ่าน data gate.
5. อัปเดต README/AGENTS/Phase MD และทดสอบก่อน merge ทุกครั้ง. เอกสารรอบพักเท่านั้น (L0; ไม่ได้รัน test ใหม่เพราะไม่มี code change).
