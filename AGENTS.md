# AGENTS.md — คู่มือสำหรับ AI ที่มาช่วยงาน (Claude / ChatGPT / Codex)

อ่านไฟล์นี้ก่อนแก้อะไรใน repo นี้ แล้วอ่าน `PROTOCOL.md` (ขั้นตอนเปลี่ยนแปลง/กันสูตรพัง — **บังคับ**), `ARCHITECTURE.md` (โครงสร้าง + วิธีเพิ่มหน้า/ต่อยอด — **บังคับก่อนเพิ่มหน้าใหม่**) และ `README.md` (รายละเอียดระบบ)

## โปรเจกต์นี้คืออะไร
Ledger Obscura: สแกนหุ้น SET จากข้อมูล NVDR + Short Sales ทุกวันทำการ → ส่งสรุปเข้า LINE (ลูกค้าจริงอ่านอยู่) + แสดงบน Dashboard
- เว็บจริง: https://ledgerobscura.com/ (Cloudflare Pages, deploy อัตโนมัติจาก `main`, build = `bash scripts/build_site.sh` → `_site/`)
- โหมดผู้ดูแล: https://ledgerobscura.com/admin/ (ผ่าน `_redirects` · ล็อกด้วย Cloudflare Access เฉพาะเจ้าของ)
- เจ้าของ: นพคุณ (สื่อสารภาษาไทย) — ผู้แนะนำการลงทุน มีลูกค้าใช้งานจริง ไม่เก็บเงิน

## แบ่งงานระหว่าง AI
| งาน | ใครถนัด |
|---|---|
| `scanner.py`, `pipeline/`, workflow, สูตรสแกน, ข้อมูล, LINE | Claude |
| ดีไซน์ UI, ภาพ/ไอคอน/โลโก้, favicon, ภาพ OG, ภาพโพสต์เพจ | ChatGPT / Codex |
| แก้ `index.html` | ใครก็ได้ แต่ต้องทำตามกฎด้านล่าง |

## กฎเหล็ก (ห้ามพัง)
0. **ทุกการแก้ต้องทำตาม `PROTOCOL.md`** — จัดระดับ L0–L4 ก่อนเริ่ม · L3 (สูตร/เกณฑ์) และ L4 (LINE) ต้องให้เจ้าของอนุมัติ
1. **ห้ามแก้ `data.json` และ `history/`** — bot เขียนเอง ทุกรอบจะทับ
2. **ห้ามเปลี่ยนพฤติกรรมการส่ง LINE** (เวลา, เนื้อหา, ผู้รับ, `alerted_date`) โดยไม่ถามเจ้าของ — ข้อความไปถึงลูกค้าจริง
3. **ห้ามใส่ secret / token ในไฟล์** — repo เป็น public; secret อยู่ใน GitHub Secrets (`LINE_CHANNEL_TOKEN`, `LINE_TARGET_ID`)
4. หน้าเว็บเป็น HTML + Tailwind CDN + JS ธรรมดา ไม่มี build ของ JS — อย่าเพิ่ม framework/bundler · ของที่ใช้ทุกหน้าอยู่ใน `shared/common.js` (แก้ = กระทบทุกหน้า) · หน้าใหม่เริ่มจาก `_template.html`
4a. **หน้าเว็บห้ามคำนวณสูตรสแกนเอง** — ใช้ `tags` / `confirmed` / `newTags` จาก data.json (ผลเดียวกับที่ส่ง LINE)
4b. **เว็บเผยแพร่เฉพาะไฟล์ที่อยู่ใน `scripts/build_site.sh`** (Cloudflare build → `_site/`) — ไฟล์/โฟลเดอร์สาธารณะใหม่ (เช่น `assets/`, หน้าใหม่) ต้องเพิ่มในสคริปต์นี้
5. Tailwind CDN ต้องเห็น **ชื่อคลาสเต็มในซอร์ส** (ดู object `C` ใน `index.html`) — ห้ามต่อสตริงคลาสแบบ `"text-" + color`
6. แก้ทีละเรื่อง commit เล็ก ๆ ตรงเข้า `main` พร้อมข้อความ commit ที่บอกว่าแก้อะไร
7. หลังแก้ `scanner.py`, `pipeline/` หรือ workflow: รัน `python -m pytest -v tests` ให้ผ่านก่อน แล้ว กด Run workflow (ไม่ติ๊ก `force_alert`) แล้วเช็กว่าเขียว — รอบที่ส่ง LINE ไปแล้วจะไม่ส่งซ้ำ
8. ทดสอบหน้าเว็บก่อน commit (เปิด `index.html` ผ่าน local server ที่มี `data.json` อยู่ข้างกัน) และดูว่า console ไม่มี error

## ตารางรัน (GitHub Actions, จ–ศ, เวลาไทย)
| เวลา | โหมด | LINE |
|---|---|---|
| 08:37 (สำรอง 09:13) | สแกนเต็ม | ส่ง (ครั้งเดียวต่อวันที่ข้อมูล) |
| 12:47 | `PRICE_ONLY` อัปเดตราคาล่าสุดอย่างเดียว | ไม่ส่ง |
| 18:33 | สแกนเต็ม + `NO_ALERT` | ไม่ส่ง |

## โครงสร้างหน้าเว็บ (ส่วนที่ต้องรู้)
`shared/common.js` (ทุกหน้า):
- `IS_ADMIN` (true เมื่อ path เป็น `/admin/`), `BASE`, `BUCKETS`, `C` — 5 กลุ่มสแกนและสีประจำกลุ่ม, `NAV` — เมนู
- ตัวจัดรูป `fmtM`, `pct`, `dtc`, `tagBadges()` · โหลดข้อมูล `getJSON()`, `getWatchlist()`
- ★ Watchlist: `loadMy()`, `saveMy(set)`, `starBtn(sym, on)` — localStorage key `lo_my_watch`
- `showToast()` · footer + disclaimer: ใส่ `<div id="siteFooter"></div>` · เมนู: `<nav id="siteNav">`

`index.html`:
- `state` — ข้อมูลทั้งหมด (`stocks`, `meta`, `watch` = ลิสต์ผู้จัดทำ, `my` = Watchlist ของลูกค้า, `trial`)
- `renderAll()` — วาดทุกอย่างใหม่ (KPI, การ์ด, กราฟ, ตาราง) เรียกหลังเปลี่ยน state
- `tagsOf()` / `confirmed()` — ใช้ `s.tags` / `s.confirmed` จาก data.json · `trialClassify()` ใช้เฉพาะตอนเจ้าของเลื่อนเกณฑ์ทดลองใน /admin/
- `renderCard()`, `renderMyCard()`, `renderWatchCard()` (แสดงเฉพาะ `/admin/`), `TABLE_COLS`
- `star(sym)` / `toggleMy()` — ปุ่ม ☆ แบบ TradingView
- localStorage อื่น: `lo_gh_token` (token ของเจ้าของ ใช้แก้ `watchlist.txt` จากหน้าเว็บ) — **ห้ามส่งออก/ห้าม log**

## Design system ปัจจุบัน
- ธีมมืด: พื้น `#020617` (slate-950), การ์ด `bg-slate-900` ขอบ `border-slate-800`, ตัวอักษร `slate-100/400/500`
- สีหลัก: sky-400 (หัวเว็บ/ลิงก์)
- สีกลุ่ม: Rebound = sky `#38bdf8` · Accum = emerald `#34d399` · Flow = violet `#a78bfa` · Short ลด = amber `#fbbf24` · Distribution = rose `#fb7185` · Watchlist = yellow
- ฟอนต์: `'Inter', 'Segoe UI', Tahoma, sans-serif` (ต้องอ่านภาษาไทยได้), ตัวเลขใช้ `.num` (tabular-nums)
- ไอคอน: Lucide (`<i data-lucide="...">`), กราฟ: Chart.js 4.4.1
- ทุกหน้าต้องใช้ได้บนมือถือ (ลูกค้าเปิดจาก LINE เป็นหลัก)

## งานดีไซน์ / Asset ที่ยังไม่มี (เหมาะกับ ChatGPT/Codex)
- โลโก้ Ledger Obscura (SVG) + favicon (`favicon.svg`, `apple-touch-icon.png` 180×180)
- ภาพ OG สำหรับแชร์ลิงก์ (`og.png` 1200×630) + meta tags ใน `<head>`
- วางไฟล์ภาพทั้งหมดใน `assets/` · ใช้ SVG ถ้าทำได้ · PNG ต้องบีบให้เล็ก (< 200 KB)
- ห้ามใช้โลโก้/เครื่องหมายของ SET, LINE, Yahoo หรือแบรนด์อื่น และห้ามใช้ภาพที่ติดลิขสิทธิ์

## ข้อความบนเว็บ / ข้อกำกับ
- ทุกหน้าที่ลูกค้าเห็นต้องมี: "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน | ผู้จัดทำอาจมีสถานะในหลักทรัพย์ที่กล่าวถึง"
- ห้ามเขียนเชิงชี้นำซื้อขาย เช่น "ซื้อเลย", "เป้า", "การันตี"

## ส่งต่องาน (Handoff)
เมื่อทำงานเสร็จ ให้เพิ่มบรรทัดใน `README.md` หัวข้อ "บันทึกการเปลี่ยนแปลง" ว่า วันที่ · ใคร (Claude/ChatGPT/Codex) · แก้อะไร · ไฟล์ไหน

## Quant Lab handoff (17 ธ.ค. 2569)
อ่าน `QUANT_PHASE2A.md` ก่อนทำ Quant/Backfill. งานวิจัยอยู่ใน `quantlab/`; outputs และ licensed exports อยู่ใน `quantlab_work/` (gitignored). ห้ามโยนข้อมูลวิจัยเข้า production history หรือ LINE. Phase 2A ยังไม่ได้รับรองข้อมูลย้อนหลัง 6 เดือน; ห้ามเรียก signal ว่า Edge จนผ่าน PROTOCOL.md.
ทุกครั้งที่พัฒนา ให้เพิ่มบันทึกใน README ข้อ 12 และอัปเดต Markdown ของ Phase ที่เกี่ยวข้อง: วันที่, Agent, scope, files, tests/results, blockers และ next step; ระบุชัดเจนหากยังไม่ merge/deploy.

## Quant Lab Phase 2B (17 ธ.ค. 2569)
อ่าน `QUANT_PHASE2B.md` ก่อนทำ Warehouse/Backtesting. `quantlab/warehouse.py` สร้าง private SQLite prototype + as-of panel, ห้ามนำค่าจาก future vintage, folder-only date หรือ legacy price ที่ไม่มี observed_at ไปใช้เป็นสัญญาณ. Archive raw verified inputs ใน `quantlab_work/archive/` เท่านั้น; อย่า commit/เปิดเผย archive, exports, DB. ไม่มีผล backtest พร้อมใช้จน Phase 2A data gate ครบและผ่าน PROTOCOL.md. สิทธิ์ Repo Write สำหรับ numfcx ได้รับการยืนยัน 17 ธ.ค. 2569 แต่ ChatGPT GitHub Integration ตอบ 403 ต่อการสร้าง tree/branch; ยังไม่ merge ให้ใช้ Desktop Codex local Git checkout ที่ authenticated. โค้ดวิจัย source-only ไม่เปิดใช้งาน production. ตรวจ main ล่าสุดก่อน apply patch ซ้ำ.

Local integration 17 ธ.ค. 2569: verified base main `4b4b5d7`, patch applied + 22 unit tests / 3 offline golden assertions PASS. ดูรายละเอียดและข้อจำกัดใน QUANT_PHASE2B.md. ถ้าอยู่ใน main แล้วห้าม apply ซ้ำ; ถ้ายังไม่อยู่ให้ใช้ Git checkout ที่ authenticated และตรวจ fast-forward ก่อน push. ห้ามใช้ credential/token ใน chat หรือปิด certificate verification. อัปเดต README/Phase Markdown ทุกครั้ง.

### Integration update — 17 ธ.ค. 2569
เจ้าของเชื่อมบัญชี GitHub `nopakun01-afk` ใหม่: ตรวจ admin/write ผ่านและ GitHub ยอมรับ exact Phase 2A–2B source tree แล้ว (แก้ข้อจำกัด connector ครั้งก่อน). หากข้อความนี้อยู่ใน `main` แสดงว่างาน source-only ถูกนำเข้า repo แล้ว; **ไม่ต้อง apply patch เก่าซ้ำ**. ยังไม่เปิด Quant Lab บน production หรือรับรอง backtest. ดูผลทดสอบและขั้นต่อไปใน QUANT_PHASE2A.md / QUANT_PHASE2B.md และ GitHub PR checks.

## Quant Lab checkpoint — 17 ธ.ค. 2569
Phase 2A–2B รวมเข้า main แล้ว (`4a6bff1`, PR #3; 22 Quant Lab unit tests และ GitHub Tests workflow ผ่าน). Phase 2C.1 เคยพักตามคำสั่งเจ้าของ ณ checkpoint ดังกล่าว. (ดู update ด้านล่างสำหรับสถานะล่าสุด) เมื่อได้รับคำสั่งให้ทำ `Phase 2C.1 ต่อ` อ่าน `QUANT_PHASE2C.md` แล้วทำเฉพาะการพิสูจน์แหล่งข้อมูลและ pilot ขนาดเล็ก ไม่ backfill ทั้งตลาด/ไม่เปลี่ยนระบบจริง; ใช้เฉพาะแหล่งที่ไม่เสียเงินและได้รับอนุญาต ไม่ขอให้เจ้าของล็อกอินหรือเปลี่ยนรหัสซ้ำ. ทุกการพัฒนาอัปเดตเอกสารตามกฎเดิม.

## Quant Lab Phase 2C.1 update — 17 ธ.ค. 2569
เจ้าของสั่งดำเนินต่อแล้ว. ตรวจ public SET pages, official source/service/terms และ snapshot จริง 7 ไฟล์ (3,044 observations, 3 session labels, validated complete keys = 0); หน้าจริง NVDR แสดง As of date แต่ raw capture เดิมไม่มี. **Data gate NOT PASSED**; ยังไม่มี authorized 3-date export pilot, verified six-month coverage, price/benchmark/universe/calendar/vintage ครบ. อ่าน matrix และแผน Backfill/Forward Collection ใน QUANT_PHASE2C.md. Phase 2C.2 ต่อได้เฉพาะ isolated private forward-capture/readiness source + tests โดยไม่ตั้ง schedule/ดึง bulk/เปลี่ยน production และตรวจสิทธิ์แหล่งข้อมูลก่อน. ห้ามอ้าง Edge หรือเผยแพร่ licensed inputs/outputs. L0 documentation update เท่านั้น.

## Quant Lab Phase 2C.2 — 17 ธ.ค. 2569
เริ่ม private forward-capture/readiness CLI source-only (`quantlab/forward.py`) + tests และเชื่อม research unit suite เข้า CI เดิมผ่าน test wrapper. อ่าน QUANT_PHASE2C.md ส่วน Phase 2C.2. Capture เฉพาะไฟล์ authorized ที่ attest วันที่/สิทธิ์ โดยเก็บ private checksummed original/import/manifest และ actual observed_at; readiness exact-date/no-lookahead candidate diagnostics, ไม่รับรอง Backtest. ไม่เปิด network, schedule, workflow/Scanner/LINE/formula/website/production changes; `backtest_ready=false`. ยังต้องพิสูจน์ 3-date exports, calendar/cutoffs, universe/CA/benchmark และ 6 เดือนก่อน event study; ห้าม commit private data.

Phase 2C.2 merged verified: `78f2962`, PR #4, GitHub Tests run 50018117996 passed (10 pytest checks including all 35 research unit tests). Implementation complete/source-only; no acquisition activated and gate remains NOT PASSED. ไม่ apply ซ้ำ; ขั้นถัดไป authorized pilot + data acquisition gate.

### Private Google Sheets staging — 17 ธ.ค. 2569
เจ้าของเลือก Google Sheets ก่อนเชื่อม Quant Lab, เดิน backfill/forward คู่ขนาน. สร้าง owner-only staging Sheet และยืนยัน native header/readback (8 tabs). Market input tabs ยังว่าง สิทธิ์/authorized 3-session exports ยังต้องพิสูจน์; ห้าม commit private Sheet ID/credentials/raw inputs/publish to website. Schema/next step ใน QUANT_PHASE2C.md; เริ่มจาก authorized manual exports + checksum แล้วค่อย private Sheet importer, schedule only when acquisition rights validated. Data gate NOT PASSED.

### Actual 3-date pilot — 17 ธ.ค. 2569
Public SET NVDR UI selected days 16 Nov–15 Dec 2026 only at test (earlier dates disabled); not 6 months. Manual Excel pilot succeeded three matching dates, 1,429 NVDR + 708 Short/SI rows imported private Sheet, 0 readback mismatches, 3 PTT OHLCV web samples joined 3/3 only as-retrieved. XLSX invalid style colors require safe read-only XML parser; header two-tier and short percentages stored fraction. Preserve original/hash and late observed_at; data gate NOT PASSED and no automated/public rights established. See QUANT_PHASE2C.md for exact evidence and next isolated adapter/authorized backfill/forward collection scope, do not commit exports/Sheet IDs or change production.

## Quant Lab Phase 2C.3 — 17 ธ.ค. 2569
สร้าง isolated `quantlab/set_export.py` และ `quantlab/sheets_bridge.py` รองรับ XLSX layout จริง (อ่าน OOXML ไม่ repair original) และ reconcile every Sheet flow row to original header/hash/actual observed_at. Apply only explicit private rights; capture original/import/manifest private and build SQLite. Local actual Sheet-to-original validation: 2,137 entries, 6 verified manifests, 3 web-price samples quarantined, repeat build unchanged, diagnostic_valid=true, backtest_ready=false; 48 research tests PASS. ไม่มี Sheet ID/market rows/credential ใน public repo; ไม่มี automatic data acquisition/schedule/production changes. ดู QUANT_PHASE2C.md. Phase 2C.4 ต่อด้วย authorized forward collection/backfill + price/benchmark/calendar/universe coverage โดยยังไม่เปิด backtest/LINE Edge.

Phase 2C.3 merged verified: `ff8f0e2` PR #5; GitHub Tests run 50025627006 PASS (10 checks including 48 research units). Main implementation complete / isolated offline; backtest gate NOT PASSED. ไม่ apply ซ้ำ. Next Phase 2C.4 authorized data collection/longer NVDR and eligible price/benchmark/calendar coverage.

## Checkpoint / PAUSED — 17 ธ.ค. 2569
เจ้าของสั่งพักงานหลัง Phase 2C.3 เสร็จ และจะกลับมาทำต่อวันศุกร์ 18 ธ.ค. 2569. **Phase 2C.4 ยังไม่เริ่ม; รอคำสั่งเจ้าของในเซสชันถัดไป**. ห้ามเปิด automated research collection/schedule, ซื้อข้อมูล, เปลี่ยน production หรือทำ backtest ระหว่างพัก. อ่าน checkpoint ท้าย QUANT_PHASE2C.md ก่อนเริ่มต่อ; Phase 2C.3 อยู่บน main แล้ว ไม่ต้องทำซ้ำ. Existing Scanner/LINE ทำงานตามเดิม.

## Product roadmap and member/Edge policy — 18 ธ.ค. 2569
อ่าน [PRODUCT_ROADMAP.md](PRODUCT_ROADMAP.md) ก่อนพัฒนา Phase 2C.4 เป็นต้นไป; ใช้เลข Phase ในนั้นเป็น product roadmap ล่าสุด. 2C.4 ยัง PAUSED/NOT STARTED จนเจ้าของสั่งเริ่ม; 2C.5 membership, 2C.6 hidden banner infrastructure, 2D–2I intelligence/backtest รวม Phase 3–4 เป็นแผน. Public free scanner, member-facing validated intelligence, owner-only formula/warehouse. Public repo ไม่เก็บ proprietary engine, member data หรือ secret; server-side entitlement, private archive/backup/restore, default-off banner. ไม่เปิด paid services/ads/payment/tracking/automation หรือเปลี่ยน production ในรอบเอกสารนี้. อ่าน storage risk/target และ gate ใน roadmap.
