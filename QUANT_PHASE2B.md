# Ledger Obscura Quant Lab — Phase 2B: Research Warehouse
17 ธันวาคม 2569 · ChatGPT/Codex · **Research prototype — source-only, ไม่เปิดใช้งาน production**

อ่าน AGENTS.md, PROTOCOL.md และ QUANT_PHASE2A.md ก่อนทำงานต่อ.

## ขอบเขตและการตัดสินใจ
L2 research preparation, แยกจาก production. มีฐานข้อมูล SQLite ชั่วคราว (stdlib; ไม่ต้องจ่าย/ติดตั้ง dependency) เพราะ executor ไม่มี DuckDB/PyArrow. Schema แยก metadata, observations, calendar sessions, effective-dated instrument master. ย้ายไป DuckDB/Parquet หลังทดสอบข้อมูลและติดตั้ง dependency ที่ได้รับอนุญาต. ไม่ได้เปลี่ยน scanner.py, pipeline/, config.json, data.json, history/, data/raw/, workflow, LINE, site. ยังไม่มีสูตร/เกณฑ์ L3, ไม่มีสัญญาณซื้อขาย.

## สิ่งที่ทำและทดสอบ
- quantlab/warehouse.py: build/audit/panel; rebuild private SQLite จาก Phase 2A validated records; integrity_check, SHA-256 observation id, metadata/source lineage; database สร้างในไฟล์ชั่วคราวก่อน replace. หากพบข้อมูลผิดให้หยุดและเก็บ DB เดิม.
- quantlab_work/archive/: local content-addressed copies ของ raw SET + canonical imports ที่ตรวจแล้ว เพื่อคง vintage เดิมเมื่อ production ดึงวันเดิมใหม่. SHA-256 ของ archive ต้องตรงกับ path; ห้าม overwrite. **ต้องรัน capture/build ต่อเนื่องเองหรืออนุมัติการตั้ง schedule ภายหลัง**; ไม่สามารถกู้ vintage ที่เคยหายไปก่อนหน้านี้. Original Excel export ต้องเก็บเองใน private exports.
- As-of panel: latest observed vintage ณ cutoff ที่กำหนดพร้อม timezone; join exact trade date + symbol; ไม่มี forward fill; mask ค่าที่ date evidence ไม่ผ่าน; ไม่เติม missing ด้วย 0; ไม่ fallback ไป vintage เก่าหากใหม่สุดมี missing. Legacy price snapshot (unknown observation timestamp/date) ไม่ถูกใช้ใน panel.
- Optional calendar: ใช้ user-supplied verified session calendar จาก Phase 2A. ไม่เดาวันเปิดตลาดจาก weekday.
- Optional instrument master: stable ID, security type, sector, effective-from/to, observed_at, source hash. ใช้ full symbol timeline ล่าสุดที่รู้ ณ cutoff; ไม่จัดประเภทด้วย suffix ของ ticker; เมื่อไม่มีข้อมูลให้ unclassified. Earliest date, lifecycle, sector, corporate action ยังต้องหาข้อมูลจริง.
- Test ชุด Phase 2A 11 + Warehouse 11 = **22 tests passed**; รวม no-lookahead, vintage revision, archive checksum, exact date join, duplicate rebuild, missing value, instrument overlap, previous DB preserved on bad input. Production regression ไม่ได้รัน (ไม่มี pytest และไม่แตะ production).

## ผลกับข้อมูลจริงใน main ที่อ่านได้ 17 ธ.ค. 2569 (snapshot 11–15 ธ.ค. 2569)
| ชุด | Observations | วัน | distinct symbols | date-supported vintage |
|---|---:|---:|---:|---:|
| Legacy Price | 1,618 | 3 | 640 | 0 |
| NVDR | 952 | 2 | 532 | 0 |
| Short/SI | 474 | 2 | 237 | 474 |
| รวม | 3,044 |  |  | 474 |

As-of 17 ธ.ค. 2569 10:15 น. (TH) ผล panel 1,082 symbol-date keys (หุ้นซ้ำข้ามวันได้):
| Source | Date unverified | Missing | Core missing | Date + core complete |
|---|---:|---:|---:|---:|
| NVDR | 952 | 130 | 0 | 0 |
| Short/SI | 0 | 608 | 217 | 257 |
| Price | 0 | 1,082 | 0 | 0 |

ครบทั้งสามแหล่ง **0 keys**. ไม่มี official calendar หรือ instrument master ใน workspace นี้. Date-supported หมายถึงพบวันที่ใน header หรือ user-attested export; ไม่ได้แปลว่าพิสูจน์เวลาที่ตลาดรับรู้ข้อมูลครั้งแรกแล้ว. Core complete หมายถึงเฉพาะ fields ขั้นต่ำ ไม่ใช่ OHLCV เต็ม/ข้อมูลพร้อม backtest. ค่า observed_at คือเวลาที่ระบบดึงข้อมูลจริง จะไม่แก้ให้ตรงวันซื้อขายย้อนหลัง. SI revision และ historical-download bias ยังเป็นข้อจำกัดชัดเจน. **backtest_ready=false โดยเจตนา**, ยังสรุป Edge ไม่ได้.

## วิธีรัน (Desktop Codex ใน checkout ที่ apply patch แล้ว)
```sh
python -m unittest discover -s quantlab/tests -v
python -m quantlab.phase2a --audit-only
python -m quantlab.warehouse build
python -m quantlab.warehouse audit
python -m quantlab.warehouse panel --as-of "2026-12-17T10:15:00+07:00" --start 2026-12-11 --end 2026-12-15
```

Outputs เฉพาะ quantlab_work/ (gitignored, ห้ามเผยแพร่):
- quantlab.sqlite3: normalized, vintage-preserving database; decimal prices/percent เป็น TEXT เพื่อไม่เสีย precision; share counts/volume เป็น INTEGER.
- warehouse_audit.json: evidence coverage และ blocker
- asof_panel.csv: rows ตาม as-of cutoff, calendar, classification, source-specific status, masked values และ provenance
- archive/: checksummed originals ของ validated inputs (ไม่ส่ง LINE/ไม่ commit)
- calendar.csv (optional, user-supplied), instrument_master.csv (optional, user-supplied)
- ข้อมูลจริงยังคง private; patch ไม่บรรจุ data rows/DB

### Instrument master แบบ point-in-time
สร้าง quantlab_work/instrument_master.csv จากแหล่งที่ได้รับอนุญาต ไม่เดา sector หรือ security type:
```csv
symbol,instrument_id,security_type,sector,valid_from,valid_to,observed_at,source_url
```
หัวตารางเท่านั้น ไม่ใช่ข้อมูลจริง. Types: common, preferred, warrant, dr, etf, fund, other, unknown. valid_to exclusive หรือว่างหากไม่ทราบวันสิ้นสุด. observed_at เวลาจริงพร้อม timezone. แต่ละ symbol/observed_at ต้องเป็น timeline ที่สมบูรณ์ตามข้อมูลที่ทราบ ณ เวลานั้น ไม่ใช่ patch บางช่วง; ห้ามช่วงเวลาซ้อนใน vintage เดียว. ระบบเลือก latest whole timeline แล้วค้นวันที่ effective เพื่อไม่คืน interval เก่าที่ถูกแก้ไข. Archive raw flow & price imports **ไม่ครอบคลุม master และ calendar**; ผู้ดูแลต้องเก็บ master แบบ append/versioned (ห้ามเขียนทับ vintage เดิม), เก็บ original และ calendar version ไว้ด้วย. Symbol ไม่ใช่ permanent ID; ต้องจัดการเปลี่ยน ticker, merger, delisting, splits, dividends ก่อน cross-time analysis.

## Handoff และ next milestone
1. ต้องทำ Phase 2A ที่ยังไม่ครบ: ทดสอบ SET export 3 วันจริง, ตรวจสิทธิ์ใช้/เก็บ, ยืนยัน NVDR report date, backfill อย่างน้อย 6 เดือน, OHLCV, index/sector, trading calendar และ instrument universe. ใช้ quantlab.stage_export พร้อม observed_at จริง; ไม่จ่ายเงินหรือเปิดบริการโดยไม่ถามเจ้าของ.
2. ทดสอบ join และ coverage ให้ครบตาม universe/วัน/แหล่งข้อมูล; ประเมิน revision และเวลาประกาศจริง. Data gap ต้องรายงาน ไม่ทดแทนด้วย 0. ถ้า historical data มีแต่ as-retrieved ให้แยก exploratory analysis จาก tradable point-in-time backtest.
3. เมื่อติดตั้ง DuckDB/Parquet ได้ ให้ migrate warehouse แบบทดสอบ parity กับ SQLite rows/as-of + hashes; schema/evidence contract ต้องไม่เปลี่ยนโดยไม่ migration.
4. หลัง data gate ผ่านจึง Phase 2C: event study; ใช้ next open, trading costs, benchmark matched, train/test time split, minimum sample, shadow/approval ตาม PROTOCOL.md. ห้ามสร้าง signal ส่งลูกค้าจนพิสูจน์และอนุมัติ.
5. GitHub current access สำหรับ numfcx ได้รับการยืนยัน pull=true push=true เมื่อ 17 ธ.ค. 2569 แต่ ChatGPT GitHub Integration ปฏิเสธทั้ง create tree และ create branch ด้วย 403 (Resource not accessible by integration); ยังไม่ merge/ไม่มีการแก้ main. ใช้ Desktop Codex ที่เปิด local Git checkout และ authenticated Git; source-only handoff สำหรับ main. Agent ถัดไปให้ checkout main ล่าสุด; ถ้าไฟล์นี้อยู่ใน main ไม่ต้อง apply patch ซ้ำ. ตรวจ diff, tests และบันทึก README; commit ตาม repo protocol. ห้ามเปิด workflow production เพียงเพื่อทดสอบ local research.

ทุกครั้งที่มีการพัฒนา: update README changelog ข้อ 12 + AGENTS.md/Markdown phase ที่เกี่ยวข้อง (date, Agent, scope, files, tests, blockers, next steps และ merge/deploy status). ไม่แก้ production data/LINE/formula without approval.

## Update — 17 ธ.ค. 2569: verified integration handoff
- Reconstructed exact remote main commit `4b4b5d708424465fb79a2e3a46225ef5e9bc5b26` (tree `70094a4bb0e1851fe2dd0b9396a5ca6bb6839c42`) using verified blob hashes; cumulative patch applied cleanly in this local checkout. Source-only commit pending authenticated push; do not claim deployed.
- Reran 22 Quant Lab unit tests: PASS. Additional 3 golden assertions (stocks, buckets, LINE text): PASS, directly called existing functions with hashed pinned GitHub inputs and a network-blocking requests stub because pytest and requests are absent. Full pytest/web smoke suite not run in this environment. Public build succeeded; six published files are byte-identical to original main; research files not published.
- Real warehouse build: 3,044 observations; backtest_ready=false. Actual GitHub connector rejected write (403) and CLI has no user authentication. Do not retry with secret tokens in chat or insecure TLS settings. Verify the latest main before fast-forwarding a local commit from a Git bundle; use an authenticated Desktop Git checkout.
- Next: historical data acquisition gate from Phase 2A; no scanner/workflow/formula/LINE changes.
- Normal Git push attempted after local commit: failed TLS certificate trust check (self-signed certificate in chain); main on GitHub was not changed. Keep TLS verification enabled. Deliver exact local commit as prerequisite-only Git bundle to authenticated desktop checkout; do not force-push.

## Integration update — 17 ธ.ค. 2569: owner account connected
- GitHub authenticated profile is `nopakun01-afk`, the repository owner; admin/write permissions confirmed. Main was still `4b4b5d708424465fb79a2e3a46225ef5e9bc5b26`; GitHub accepted the exact prepared source tree `1ae28c217addc5a94fc9befc4226b887bfc2727b`. Earlier connector refusal is historical, not a pending login task.
- Reran 22 local Quant Lab unit tests: PASS; source audit: 3,044 observations, backtest_ready=false. Existing full regression/smoke suite previously could not be run locally; see GitHub PR checks for CI evidence. No production scanner/workflow/LINE run for this research-only change.
- When this document is visible on main, Phase 2A–2B source integration is complete (do not reapply the old patch), but there is no deployed/new live signal or validated Edge. Next: historical data acquisition and validation gate; six months minimum.

## Checkpoint — 17 ธ.ค. 2569
Phase 2A–2B source-only merge สำเร็จบน main (`4a6bff1`, [PR #3](https://github.com/nopakun01-afk/ledger-obscura/pull/3)); 22 unit tests และ GitHub Tests workflow (run 49978181230) ผ่าน. Backtest ยังไม่พร้อม. เจ้าของให้พัก Phase 2C.1 ไว้ก่อน; แผนและเกณฑ์เริ่มงานต่ออยู่ใน `QUANT_PHASE2C.md`. ไม่เริ่มงานหรือเก็บข้อมูลใหม่ด้วย Phase 2C จนกว่าเจ้าของสั่ง; scanner เดิมทำงานตามปกติ.
