# ARCHITECTURE.md — โครงสร้างระบบ และวิธีต่อยอดโดยไม่พัง

อ่านคู่กับ `PROTOCOL.md` (ขั้นตอนแก้) และ `AGENTS.md` (กฎสำหรับ AI)
สัญลักษณ์: ✅ = มีแล้ว · 🔧 = แผน ยังไม่ได้ทำ

---

## 1. หลักการ 5 ข้อ (ใช้ตัดสินทุกครั้งที่ต่อยอด)
1. **คำนวณที่เดียว แสดงหลายที่** — สูตร/คะแนน/tags คำนวณใน Python เท่านั้น หน้าเว็บทุกหน้า "อ่าน" อย่างเดียว ไม่คำนวณสูตรเอง
2. **หน้าเว็บคุยกับระบบผ่าน "data contract" เท่านั้น** — ไฟล์ JSON ที่มีโครงสร้างตายตัว (ข้อ 4) · หน้าใหม่ห้ามไปอ่านไฟล์ภายในอื่น
3. **ของที่ใช้ร่วมกันอยู่ที่เดียว** — header, เมนู, footer/disclaimer, ตัวจัดรูปตัวเลข, Watchlist ดาว อยู่ใน `shared/` · หน้าใหม่ห้ามก๊อปโค้ดพวกนี้ไปแก้เอง
4. **เพิ่มได้ ห้ามเปลี่ยน/ลบ** — เพิ่ม field ใหม่ใน JSON ได้เสมอ · เปลี่ยนชื่อ/ลบ field = เพิ่ม `schemaVersion` และแก้ทุกหน้าที่ใช้ในคราวเดียว
5. **ข้อมูลดิบเก็บถาวร** — ทุกอย่างที่คำนวณต้องสร้างใหม่จากข้อมูลดิบได้ (สูตรเปลี่ยน → รันย้อนหลังใหม่ได้)

---

## 2. ภาพรวม

### ตอนนี้ (15 ธ.ค. 2569)
```
Cloudflare Worker cron (worker/) ──► workflow_dispatch (mode) ─┐   (cron ของ GitHub = สำรอง)
GitHub Actions ──────────────────────────────────────────────┴► scanner.py (ตัวเรียกอย่างเดียว) ──► pipeline/run.py
                             ├─ fetch.py     ดึง SET (Playwright) + Yahoo (yfinance) → data/raw/
                             ├─ validate.py  เช็กจำนวนแถว NVDR / วันที่ข้อมูล
                             ├─ features.py  รวมตาราง, DTC, NVDR มูลค่า, ตัวชี้วัดหลายวัน (history/)
                             ├─ signals.py   classify() + เรียงกลุ่ม  ← สูตร (L3)
                             ├─ publish.py   เขียน history/ + data.json + ราคา live (commit เข้า main)
                             └─ notify.py    ส่ง LINE ลูกค้า / เจ้าของ  ← ข้อความ (L4)
main ──► Cloudflare Pages (build: scripts/build_site.sh → _site/ เฉพาะไฟล์สาธารณะ) ──► index.html + shared/common.js (แสดง `tags` จาก data.json · ไม่คำนวณสูตรเอง)
```
จุดเสี่ยง: ~~สูตรอยู่ 2 ที่~~ (ขั้น F: เว็บอ่าน `tags` จาก data.json · เหลือสำเนาสูตรเฉพาะแถบทดลองเกณฑ์ใน /admin/) · ~~ไม่เก็บข้อมูลดิบ~~ (ขั้น B) · ~~ไฟล์ระบบเปิดสาธารณะ~~ (แก้แล้ว 15 ธ.ค.) · ทุก commit ข้อมูลทำให้ Pages build ใหม่

### เป้าหมาย
```
ตัวตั้งเวลา (GitHub cron → 🔧 Cloudflare Worker cron)
   │
   ▼
pipeline/ (Python, แยกขั้น)
   1 fetch      ดึง SET / Yahoo            → data/raw/YYYY-MM-DD/*.json   (ห้ามแก้ เก็บถาวร)
   2 validate   เช็กจำนวนแถว/วันที่/ราคา    → หยุด + แจ้งเจ้าของถ้าผิด
   3 features   NVDR z-score, SI, DTC ...  → data/derived/
   4 signals    จัดกลุ่ม/คะแนน (formulaVersion) + tags_next (shadow)
   5 publish    สร้างไฟล์ตาม data contract → site/data/*.json
   6 notify     LINE ลูกค้า / LINE เจ้าของ (แยกช่อง)
   │
   ├─ branch `data`  ← เก็บ raw/derived (ไม่ทำให้เว็บ build) 🔧
   └─ site/          ← Cloudflare Pages เผยแพร่เฉพาะโฟลเดอร์นี้ 🔧
                        หน้าเว็บหลายหน้า อ่านเฉพาะ site/data/
backtest/ ใช้ขั้น 3–4 ชุดเดียวกับ pipeline (สูตรเดียวกัน 100%) 🔧
```

---

## 3. โครงสร้างโฟลเดอร์เป้าหมาย 🔧
```
/
├─ pipeline/            โค้ด Python แยกตามขั้น (fetch, validate, features, signals, publish, notify)
├─ backtest/            สคริปต์ + รายงานผล (YYYY-MM-DD-ชื่อ.md)
├─ tests/               regression test + smoke test หน้าเว็บ
├─ config.json          เกณฑ์ + formulaVersion
├─ site/                ← สิ่งเดียวที่สาธารณะเห็น
│  ├─ index.html        หน้าหลัก (ภาพรวมสแกน)
│  ├─ stock.html        หน้ารายหุ้น  (?s=PTT)
│  ├─ backtest.html     ผลย้อนหลังของสัญญาณ
│  ├─ sector.html       Sector Flow
│  ├─ _template.html    ต้นแบบสำหรับสร้างหน้าใหม่
│  ├─ shared/
│  │  ├─ common.js      โหลดข้อมูล, ตัวจัดรูป, เมนู, footer, Watchlist ดาว
│  │  └─ common.css
│  ├─ assets/           โลโก้, favicon, og.png
│  ├─ data/             ไฟล์ตาม data contract (publish สร้าง)
│  └─ _redirects        /admin/ ฯลฯ
└─ docs: README.md, AGENTS.md, PROTOCOL.md, ARCHITECTURE.md
```

---

## 4. Data contract (ไฟล์ที่หน้าเว็บอ่านได้)

ทุกไฟล์มี `schemaVersion` และ `generatedAt`

| ไฟล์ | เนื้อหา | ใครใช้ | สถานะ |
|---|---|---|---|
| `data.json` → 🔧 `site/data/latest.json` | ผลสแกนล่าสุดทุกหุ้น + `live` | index | ✅ (ยังไม่มี schemaVersion) |
| `site/data/stocks/{SYMBOL}.json` | ประวัติ 60–250 วันของหุ้นตัวเดียว (NVDR, SI, DTC, ราคา, tags) | stock | 🔧 |
| `site/data/market.json` | ภาพรวมตลาด: NVDR รวม, breadth, regime | index, sector | 🔧 |
| `site/data/sectors.json` | flow รายกลุ่มอุตสาหกรรม | sector | 🔧 |
| `site/data/backtest.json` | สรุปผลย้อนหลังต่อกลุ่ม/เวอร์ชันสูตร | backtest | 🔧 |
| `site/data/status.json` | ผลรันล่าสุด: เวลา, จำนวนแถว, % ราคา, error | admin | 🔧 |

**field ต่อหุ้นใน latest.json (ห้ามเปลี่ยนชื่อ)**:
`symbol, nvdrNet, nvdrPct, nvdrValueM, shortVol, shortPct, shortOutVol, shortOutPct, daysToCover, close, chgPct, volume, volRatio, avgVol20, tradeValueM, nvdrStreak, nvdr5, nvdr5ValueM, shortFadeStreak, fadeFromOutPct, prevShortPct, eligible, tags, newTags, confirmed, live{price, chgPct, date}`
ระดับไฟล์: `schemaVersion, formulaVersion, data_date, data_date_th, updated_at, basis, history_days, counts, alerted_date, live_at` ✅

กฎ: หน้าเว็บต้องรับมือ field ที่ไม่มี/เป็น null ได้เสมอ (แสดง "-") — ข้อมูลบางวันอาจขาด

---

## 5. วิธีเพิ่มหน้าใหม่ (ไม่ให้หน้าเดิมพัง)
0. **ไฟล์/โฟลเดอร์สาธารณะใหม่ทุกตัวต้องเพิ่มใน `scripts/build_site.sh`** (รายการ `PUBLIC` / `PUBLIC_DIRS`) ไม่อย่างนั้นจะไม่ขึ้นเว็บ ✅
1. คัดลอก `_template.html` → `ชื่อหน้า.html` (ที่ root, คำแนะนำอยู่หัวไฟล์) ✅
2. ใช้ของจาก `shared/common.js` เท่านั้นสำหรับ: header, เมนู, footer + disclaimer, โหลด JSON, จัดรูปตัวเลข, ดาว Watchlist
3. อ่านข้อมูลจาก `site/data/` ตามตารางข้อ 4 เท่านั้น — ถ้าต้องการข้อมูลใหม่ → เพิ่มไฟล์/field ในขั้น publish (เป็นงาน L2 ตาม PROTOCOL)
4. เพิ่มเมนูที่ `shared/common.js` จุดเดียว (ทุกหน้าได้เมนูใหม่พร้อมกัน)
5. ห้ามแก้ `shared/` เพื่อหน้าเดียว — ถ้าจำเป็นต้องแก้ ถือว่าแก้ทุกหน้า → ทดสอบทุกหน้า
6. รัน smoke test 🔧: เปิดทุกหน้าในเบราว์เซอร์อัตโนมัติ เช็กว่าไม่มี console error และมีข้อมูลขึ้น
7. ลงตารางข้อ 4/บันทึก README

**localStorage keys (ห้ามชนกัน — ประกาศที่นี่ก่อนใช้)**
| key | ใช้ทำอะไร |
|---|---|
| `lo_my_watch` | ★ Watchlist ของลูกค้า (array ของ symbol) |
| `lo_gh_token` | token ของเจ้าของ (admin) — 🔧 ย้ายไป Worker |
| `lo_text_size` | ความชอบขนาดตัวอักษรของ Dashboard: `compact` / `comfortable` (default) / `large` · เก็บเฉพาะในเบราว์เซอร์ |

---

## 6. ข้อจำกัดของบริการ (เช็กก่อนเพิ่มรอบรัน/หน้า/ข้อมูล)
| บริการ | ขีดจำกัดฟรี | ใช้อยู่ประมาณ | หมายเหตุ |
|---|---|---|---|
| Cloudflare Pages | 500 builds/เดือน | ~90+ | ทุก commit = 1 build → แยก branch `data` ช่วยได้ |
| Cloudflare Pages | 20,000 ไฟล์/ไซต์ | น้อย | ไฟล์ต่อหุ้น ~550 ไฟล์ ยังสบาย |
| GitHub Actions | ไม่จำกัด (public) · 2,000 นาที/เดือน (private) | ~150 นาที | ถ้าเปลี่ยนเป็น private ต้องระวัง backfill |
| GitHub repo | ควรต่ำกว่า ~1 GB | เล็กมาก | backfill หลายปี → พิจารณา R2 |
| LINE OA | โควตาตามจำนวนผู้รับ | — | ห้ามเพิ่มรอบส่งโดยไม่คำนวณโควตา |

ตัวเลขขีดจำกัดอาจเปลี่ยน — เช็กเอกสารผู้ให้บริการก่อนตัดสินใจใหญ่

---

## 7. แผนย้ายจากปัจจุบัน → เป้าหมาย (ทำทีละขั้น แต่ละขั้นระบบต้องใช้งานได้)

| ขั้น | งาน | ระดับ (PROTOCOL) | ผลต่อลูกค้า |
|---|---|---|---|
| A ✅ | ~~ย้ายไฟล์เว็บเข้า `site/`~~ → ทำแบบไม่ย้ายไฟล์: `scripts/build_site.sh` คัดไฟล์สาธารณะไป `_site/` + Pages output = `_site` (15 ธ.ค.) | L2 | ไม่มี (ลิงก์เดิมใช้ได้) |
| B ✅ | เก็บข้อมูลดิบ `data/raw/YYYY-MM-DD/` ทุกรอบสแกนเต็ม + `schemaVersion`/`formulaVersion` (15 ธ.ค.) · เก็บเฉพาะตาราง SET (ราคา Yahoo ดึงย้อนหลังใหม่ได้) | L2 | ไม่มี |
| C ✅ | แยก LINE แจ้งเตือนเจ้าของออกจากกลุ่มลูกค้า (`LINE_OWNER_ID` · 15 ธ.ค.) | L4 | ลูกค้าไม่เห็นข้อความ error อีก |
| D ✅ | regression test (golden scan 2026-12-14 + ข้อความ LINE ตรงทุกตัวอักษร) + smoke test หน้าเว็บ ใน Actions `tests.yml` (15 ธ.ค.) | L2 | ไม่มี |
| E ✅ | แยก `scanner.py` → `pipeline/` (ผลต้องเหมือนเดิม 100% — วัดด้วย regression test) · 15 ธ.ค.: golden test ผ่าน + `run()` เก่า/ใหม่ให้ data.json, history, ข้อความ LINE ตรงกันทุกไบต์ · เหลือ Run workflow จริง 1 รอบ | L2 | ไม่มี |
| F ✅ | หน้าเว็บอ่าน `tags` / `confirmed` จาก JSON แทนคำนวณเอง + `shared/common.js` (BUCKETS, สี, ตัวจัดรูป, โหลดข้อมูล, ★ Watchlist, toast, footer+disclaimer, เมนู `NAV`) + `_template.html` (ที่ root, ไม่เผยแพร่) · 15 ธ.ค.: smoke test 8 ข้อผ่าน, จำนวนต่อกลุ่มตรง data.json · ไฟล์อยู่ที่ root ตามขั้น A (ไม่ได้ย้ายเข้า `site/`) | L1 | ไม่มี (หน้าตาเดิม) |
| G | branch `data` แยกข้อมูลออกจาก main | L2 | ไม่มี |
| H | backfill + backtest + `backtest.html` | L2/L3 | หน้าใหม่ |
| I | `stock.html` + `stocks/{SYMBOL}.json` | L1/L2 | หน้าใหม่ |
| J | Worker cron, ย้าย token ไป Worker, R2/D1 ถ้าข้อมูลโต · **ทำก่อนกำหนดเฉพาะ Worker cron** (15 ธ.ค., `worker/`) เพราะ cron ของ GitHub ไม่ยิง — Worker แค่กด workflow_dispatch สแกนยังรันบน Actions | L2 | ไม่มี (ลูกค้าได้ LINE ตรงเวลา) |

กฎ: ห้ามข้ามขั้น A–F ไปทำหน้าใหม่ (H–I) — ไม่อย่างนั้นหน้าใหม่จะก๊อปสูตร/โค้ดซ้ำ และพังพร้อมกันเมื่อแก้

