# Ledger Obscura Quant Lab — Phase 2A
วันที่ 17 ธันวาคม 2569 · ChatGPT/Codex · สถานะ: **staging prototype — source-only, ไม่เปิดใช้งาน production**

## เป้าหมาย
สร้างเส้นทางจากข้อมูลย้อนหลังที่ได้รับอนุญาตให้ใช้ ไปเป็นข้อมูลวิจัยที่ตรวจสอบแหล่งที่มาได้ ก่อนทำ Data Warehouse/Backtest ใน Phase 2B–2C. ยังไม่เพิ่มสูตรหรือ Signal. งานนี้แยกจาก Scanner production (L2 research preparation); ไม่มีการเรียก LINE, เปลี่ยน workflow, config, site, data.json, history/ หรือ data/raw/.

## หลักฐานจาก repository main ที่ตรวจ 17 ธ.ค.
| ชุด | วันข้อมูล | จำนวนแถว |
|---|---|---:|
| legacy history | 11 ธ.ค. 2026 | 536 |
| legacy history | 14 ธ.ค. 2026 | 539 |
| legacy history | 15 ธ.ค. 2026 | 543 |
| raw NVDR | 14 ธ.ค. 2026 | 475 |
| raw NVDR | 15 ธ.ค. 2026 | 477 |
| raw short/SI | 14 ธ.ค. 2026 | 237 |
| raw short/SI | 15 ธ.ค. 2026 | 237 |

ผล audit: 3,044 observations (1,618 legacy price + 952 NVDR + 474 short) จาก 7 ไฟล์; ไม่พบข้อผิดพลาด parser; **ไม่ใช่ 3,044 หุ้นหรือหลักฐานว่ามี 3,044 signals**. Short มีวันที่ระบุใน header ทั้งสองวัน; 128 และ 129 symbols ตามลำดับมี short volume กับ outstanding volume เป็นตัวเลขทั้งคู่. NVDR header ที่เก็บไว้ไม่มีวันที่ จึง mark folder_only, ไม่ยืนยันวันที่ด้วย short table แทน. Legacy price ไม่มี source price date, observed_at หรือ OHLCV ครบ จึง mark snapshot_only. ห้ามใช้ค่าที่ production merge เติม 0 เป็นหลักฐานว่าธุรกรรมไม่มี; dash/blank เก็บ null จนทราบความหมายที่ถูกต้อง. ค่ากระทบจากการแก้ไขย้อนหลังของ short/SI ต้องแยก vintage ไม่ใช้ revision ในอนาคตทดแทนข้อมูลที่ทราบในวันนั้น.

## Source availability (หลักฐานจากหน้า public ไม่ได้ทดสอบ download สด)
| Source | ช่องทาง | สถานะ |
|---|---|---|
| NVDR รายหุ้น | https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock | หน้า SET มี select date + Export Excel; ต้องทดสอบ earliest date, ข้อมูลรายวัน, layout, สิทธิ์เก็บ/ใช้ |
| Short/SI | https://www.set.or.th/th/market/statistics/short-sales/total-short-sales | หน้า SET ระบุค้นหาย้อนหลังไม่เกิน 6 เดือน + Export Excel; ต้องทดสอบ export ช่วงและวันที่ SI แยกจาก short; SI ถูกแก้ย้อนหลังได้ |
| SET ข้อมูล API | https://www.set.or.th/app/online-data/short-sales-nvdr | API ทางการ ต้องติดต่อ/ตรวจเงื่อนไขและค่าบริการก่อน ไม่สมัครหรือซื้อข้อมูล |
| ข้อมูลย้อนหลังตามคำขอ | https://www.set.or.th/th/services/connectivity-and-data/data/data-request | ทางเลือกหาก web export ไม่ครบ; ไม่สั่งซื้อ |
| ราคา OHLCV | Yahoo Finance ที่ scanner ใช้ + ตัวเลือก SET export ที่ได้รับอนุญาต | scanner ดึง 45 วันแล้วเลือกเฉพาะ bar ล่าสุด; ยังไม่ได้ทดสอบการเก็บย้อนหลังหรือสิทธิ์เผยแพร่ |
| ธปท. | https://portal.api.bot.or.th/portal/catalogue-products/exchange-rates-1 | API มีเอกสารและ token; ไว้ Phase ต่อไปหลังตรวจเงื่อนไข ไม่สมัคร |
| SEC Open Data | https://secopendata.sec.or.th/ | candidate สำหรับ insider, filings; ยังไม่ยืนยัน dataset/endpoint |

**ห้ามถือว่าข้อมูลบนเว็บฟรีสำหรับใช้งานหรือเผยแพร่ต่อ**. ก่อนดึงปริมาณมาก ให้ตรวจเงื่อนไขเว็บไซต์และสิทธิ์ใช้งาน (research vs redistribution). Repository เป็น public; เก็บ exports/raw จาก Phase 2A เฉพาะ local private workspace ไม่ commit หรือ publish. ไม่ bypass authentication, rate limits, robots/access controls. ไม่มี paid API, registration หรือ credential ใหม่.

## วิธีใช้งานใน repo
Python 3.11+ (stdlib); XLSX ใช้ openpyxl optional หรือ save เป็น UTF-8 CSV. ไม่ต้องแก้ production dependencies.

```sh
python -m unittest discover -s quantlab/tests -v
python -m quantlab.phase2a --audit-only
python -m quantlab.phase2a
```

ไฟล์ output ที่ไม่ถูก commit: quantlab_work/observations.csv (long table), coverage.csv, audit.json. Raw data ที่ได้มายังอยู่ในที่เดิม; ไม่เขียนทับ. Observations แยก kind, trade_date, symbol, observed_at, source_url, date_evidence, input_path/input_sha256, original_sha256/name (manual import), version. เก็บ decimal/จำนวนหุ้นตามต้นฉบับ; blank = unknown. ไม่ทำ FX/composite scores. สถานะ backtest_ready = false โดยเจตนาใน Phase 2A.

### Import historical export ที่ได้รับอนุญาต
1. ขอ/ดาวน์โหลดตัวอย่าง 3 วัน: วันที่ล่าสุด, 1 เดือนก่อน, ประมาณ 6 เดือนก่อน (วันเปิดตลาด) ผ่านหน้าทางการ; ดูวันที่จริงใน worksheet/header + ตรวจจำนวน rows, หัวคอลัมน์, หน่วย shares/baht/%. ถ้าค้นหาไม่ได้หรือมี sign-in/charge ให้หยุด.
2. เก็บ original file ในพื้นที่ private นอก repo หรือ quantlab_work/exports/; บันทึก timestamp **ตอนดาวน์โหลดจริง** พร้อม timezone; ห้าม backdate observed_at ให้เท่ากับวันซื้อขาย. เก็บ source URL, workbook, วันที่จริง. สำหรับ multi-date short ต้องยืนยันว่า short trading date และ outstanding date ตรงกัน; หากไม่ตรงให้แยกและอย่า stage รวม.
3. แมปหัวคอลัมน์อย่างชัดแจ้ง. ตัวอย่างด้านล่างใช้หัวคอลัมน์สมมติ (เปลี่ยนให้ตรง export จริง) และเวลาเป็นตัวอย่างเท่านั้น. ตรวจสิทธิ์/วันที่แล้วจึงใส่ --attest.

```sh
python -m quantlab.stage_export "quantlab_work/exports/nvdr.xlsx" \
  --kind nvdr --source "https://www.set.or.th/th/market/statistics/nvdr/trading-by-stock" \
  --observed-at "2026-12-17T10:00:00+07:00" --trade-date 2026-12-14 \
  --field "symbol=Symbol" --field "net_shares=Net" --field "buy_shares=Buy" \
  --field "sell_shares=Sell" --attest
```

หากหลายวันเลือก --date-column "Trade Date" แทน --trade-date; date cell ต้องเป็น ISO YYYY-MM-DD หรือ Excel date. ใช้ --header-row และ --sheet หากจำเป็น. ห้ามใส่ค่า 0 แทน '-' หรือแปลงหน่วยโดยไม่บันทึก. Excel ที่มี merged headers หรือสูตรไม่ครบ ให้ตรวจและแปลงเป็น CSV ด้วยตนเองก่อน.
- NVDR core: net_shares; optional buy_shares, sell_shares, total_shares, nvdr_pct.
- Short core: short_shares, outstanding_shares; optional local_short_shares, nvdr_short_shares, short_value_baht, short_pct, local_outstanding_shares, nvdr_outstanding_shares, outstanding_pct.
- Price core: open, close, volume; optional high, low, adjusted_close; ต้องจัดการ corporate actions, delisted securities และ instrument master ก่อน backtest.
- ตัวอย่าง price export จากบริการที่ได้รับอนุญาต ให้ใช้ --kind price และ --field "symbol=Symbol" --field "open=Open" --field "close=Close" --field "volume=Volume" --date-column "Date" พร้อม source/observed-at/attest. ไม่มี auto-crawler ที่สมมติ selector หรือ API.

หลัง stage แล้วรัน audit ใหม่. สร้าง quantlab_work/calendar.csv จากปฏิทินวันทำการที่ตรวจสอบแล้ว (column trade_date, YYYY-MM-DD, ไม่ซ้ำ); audit จะแสดงวันขาดตาม dataset. ความครอบคลุมระดับวันไม่เท่ากับทุกหลักทรัพย์ครบ; Phase 2B ต้องสร้าง universe membership/instrument master/corporate actions. ชื่อหุ้นที่ลงท้ายตัวเลขอาจเป็นหุ้นสามัญ จึงไม่ใช้ heuristic ตัด DR ด้วย regex ของ production ใน staging.

## เกณฑ์ส่งต่อ Phase 2B
- [x] อ่าน repo snapshot โดยไม่แก้ production.
- [x] ทำ offline staging parser + import tool + coverage audit + SHA-256 provenance + tests 11 cases.
- [x] audit snapshot จริง 7 ไฟล์: 3,044 records, 0 parser errors.
- [ ] ทดสอบการดาวน์โหลดจริง SET historical NVDR/Short/SI แบบได้รับอนุญาต (3 วันก่อน bulk), ตรวจ source terms.
- [ ] ได้อย่างน้อยหกเดือน และ official exchange calendar; เก็บ provenance, date/row-count validation, market/instrument universe และ price OHLCV ที่ match วัน.
- [ ] ออกแบบ Data Warehouse (DuckDB/Parquet) + point-in-time as-of joins. Historical export ที่เพิ่งดาวน์โหลด = as-retrieved/revised history ไม่ใช่ point-in-time original publication. Backtest ที่ใช้ revised data ต้องติด label และไม่อ้างว่าเป็น tradable edge.
- [ ] ตรวจ regression ทั้งระบบก่อนรวมกับ production. L3/L4 ต้องอนุมัติ + backtest/shadow ตาม PROTOCOL.md.

## Handoff ให้ทุก Agent
- Phase 2A isolated prototype; ไม่มี signal ใหม่, ไม่มี changes ต่อ scanner/notify/config/workflow/UI, ไม่เปิด workflow production.
- ไฟล์: quantlab/phase2a.py, quantlab/stage_export.py, quantlab/tests/test_phase2a.py, QUANT_PHASE2A.md, AGENTS.md, README.md, .gitignore.
- ทดสอบ command ด้านบน; production pytest ยังไม่ได้รัน (pytest ไม่มีใน environment และไม่ได้แก้ production).
- สิทธิ์ Write ของ numfcx ได้รับการยืนยันเมื่อ 17 ธ.ค. 2569 แต่ ChatGPT GitHub Integration ปฏิเสธการสร้าง tree/branch (403 Resource not accessible by integration); ยังไม่ merge. source-only handoff สำหรับ main ผ่าน Desktop Codex ที่ใช้ Git authentication. Agent ถัดไปให้ checkout main ล่าสุด อ่าน AGENTS.md/PROTOCOL.md แล้วรัน tests และตรวจ diff ก่อนเปลี่ยนแปลง (ไม่แก้ช่วง freeze). ไม่ต้อง apply patch ซ้ำถ้าไฟล์นี้อยู่ใน main.
- ทุก Agent ที่พัฒนาต่อ: อัปเดต README ข้อ 12 (วันที่, Agent, สิ่งที่แก้, ไฟล์, ผลทดสอบ) และอัปเดต QUANT_PHASE2A.md/เอกสาร Phase ล่าสุด (สถานะ, ข้อจำกัด, data contract, next action). ถ้ายังไม่ได้ merge ให้ระบุชัด.

## Update 17 ธ.ค. 2569 — Phase 2B
สร้าง private SQLite warehouse + vintage archive และ as-of panel แล้ว (source-only, ไม่เปิดใช้งาน production). อ่าน QUANT_PHASE2B.md. การเก็บ archive ช่วยรักษา observed_at รุ่นเก่าหลัง production overwrite แต่ยังไม่ได้เก็บย้อนหลังที่หายไป และยังไม่ได้ทดสอบ historical export 6 เดือนจริง. Tests รวม 22 ผ่าน; Phase 2A data acquisition gate ยังไม่ครบ.

## Integration update — 17 ธ.ค. 2569
Rechecked main base `4b4b5d7` and reran all 22 Phase 2A/2B unit tests: PASS (including 11 Phase 2A tests); real-repo audit: 3,044 observations, backtest_ready=false. เจ้าของเชื่อม GitHub owner account แล้ว; integration นี้เป็น source-only. หากเอกสารอยู่ใน main แล้ว ไม่ต้อง apply patch ซ้ำ. ขั้นต่อไปยังคงเป็น data acquisition gate ไม่ใช่เปิดใช้ signal.
