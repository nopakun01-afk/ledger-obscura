# Ledger Obscura · SET Smart Flow & Short Scanner

ระบบสแกนหุ้น SET จากข้อมูล **NVDR** + **Short Sales** ของตลาดหลักทรัพย์ฯ ทุกเช้าวันทำการ
ส่งสรุปเข้า **LINE** และแสดงผลบน **Dashboard**

- เว็บหลัก: https://ledgerobscura.com/ (Cloudflare Pages)
- สำรอง: https://ledger-obscura.pages.dev/ · https://nopakun01-afk.github.io/ledger-obscura/ (GitHub Pages เดิม)
- โหมดผู้ดูแล: https://ledgerobscura.com/admin/ (ล็อกด้วย Cloudflare Access · ล็อกอินด้วยบัญชี Cloudflare nopakun01@gmail.com)
- Repo: https://github.com/nopakun01-afk/ledger-obscura

> อัปเดตล่าสุด: 15 ธ.ค. 2569 (2026-12-15) 10:00 · **AI ที่มาช่วยงาน (Claude / ChatGPT / Codex) อ่าน `AGENTS.md` ก่อน**

---

## 1. ภาพรวมการทำงาน

```
GitHub Actions รัน scanner.py (จ–ศ, เวลาไทย)
   • 08:37 สแกนเต็ม + ส่ง LINE   • 09:13 รอบสำรอง (ไม่ส่งซ้ำถ้ารอบแรกส่งแล้ว)
   • 12:47 PRICE_ONLY: อัปเดตราคาล่าสุดใน data.json อย่างเดียว (ไม่สแกน SET, ไม่ส่ง LINE)
   • 18:33 สแกนเต็ม + NO_ALERT (อัปเดตเว็บ ไม่ส่ง LINE)
   │
   ├─ Playwright เปิดเว็บ SET
   │    • NVDR trading-by-stock   (แบ่งหน้า 100 แถว/หน้า → วนกด "ถัดไป" จนครบ ~474 ตัว)
   │    • Short sales total       (หน้าเดียว ~236 ตัว)
   ├─ yfinance ดึงราคา/วอลุ่ม (.BK) ย้อนหลัง ~45 วัน
   ├─ อ่าน history/*.json ย้อนหลัง (สูงสุด 10 วัน) → คำนวณสูตรหลายวัน
   ├─ จัดกลุ่ม 5 กลุ่ม (เกณฑ์จาก config.json)
   ├─ yfinance ดึง "ราคาล่าสุด" แยกอีกชุด (period 5d, ช้ากว่าจริง ~15 นาที) → field live
   ├─ เขียน data.json + history/YYYY-MM-DD.json → commit กลับเข้า repo
   └─ ส่ง LINE (ถ้าวันที่ข้อมูลนี้ยังไม่เคยส่ง)

commit ใหม่ → Cloudflare Pages + GitHub Pages deploy หน้าเว็บอัตโนมัติ
```

ข้อมูลเป็นของ **วันทำการก่อนหน้า** (T-1) วันที่ข้อมูลอ่านจากหัวตารางของ SET
- ราคาที่ใช้คำนวณสแกน (`close`, `chgPct`, ✅) = ราคาของวันที่ข้อมูล · ราคาล่าสุด (`live`) แยกต่างหาก ไม่กระทบการจัดกลุ่ม
- GitHub cron อาจช้า/ข้ามได้ช่วงคนใช้เยอะ จึงเลี่ยงนาที :00/:30 และมีรอบสำรอง 09:13
- รอบเย็นไม่ตั้ง `alerted_date` → ถ้าเย็นได้ข้อมูลวันใหม่แล้ว เช้าถัดไปยังส่ง LINE ของวันนั้นตามปกติ

---

## 2. ไฟล์ใน repo

| ไฟล์ | หน้าที่ |
|---|---|
| `scanner.py` | ตัวเรียกที่ workflow ใช้ (`python scanner.py`) → `pipeline.run.main()` · re-export ชื่อเดิมให้ tests |
| `pipeline/` | โค้ดสแกนแยกขั้น: `fetch.py` (SET/Yahoo), `validate.py`, `features.py`, `signals.py` (**สูตร** `classify()`), `publish.py` (history/data.json), `notify.py` (**LINE**), `run.py` (ลำดับขั้น + โหมด NO_ALERT/PRICE_ONLY), `common.py` (ค่าคงที่/ตัวช่วย) |
| `index.html` | Dashboard (Tailwind + Chart.js + Lucide จาก CDN) · แสดง `tags` จาก data.json (ไม่คำนวณสูตรเอง) |
| `shared/common.js` | ของที่ใช้ทุกหน้า: กลุ่ม/สี, ตัวจัดรูป, โหลดข้อมูล, ★ Watchlist, toast, footer + disclaimer, เมนู |
| `_template.html` | ต้นแบบหน้าใหม่ (ไม่เผยแพร่) — คัดลอกแล้วทำตามคำแนะนำหัวไฟล์ |
| `config.json` | **เกณฑ์สแกนที่เดียว** ใช้ทั้ง LINE และเว็บ + รูปแบบข้อความ LINE |
| `watchlist.txt` | รายชื่อหุ้น Watchlist บรรทัดละ 1 ตัว (`#` = คอมเมนต์) |
| `watchlist.json` | ของเก่า **ไม่ได้ใช้แล้ว** (ใช้เมื่อไม่มี watchlist.txt) |
| `data.json` | ผลสแกนล่าสุด (bot เขียน) |
| `history/YYYY-MM-DD.json` | snapshot รายวัน สำหรับสูตรหลายวัน/backtest (bot เขียน) · มี `formulaVersion` |
| `data/raw/YYYY-MM-DD/set_nvdr.json`, `set_short.json` | **ข้อมูลดิบจาก SET ตามที่ดึงมา** (แถว + หัวตาราง) ~50KB/วัน · ห้ามแก้ · ใช้รันสูตรใหม่ย้อนหลัง (เริ่ม 15 ธ.ค.) |
| `scripts/build_site.sh` | Cloudflare build: คัดเฉพาะไฟล์สาธารณะไป `_site/` |
| `.github/workflows/update_set.yml` | cron (UTC): `37 1` / `13 2` / `47 5` (PRICE_ONLY) / `33 11` (NO_ALERT) จ–ศ · ปุ่ม Run workflow มีตัวเลือก `force_alert` |
| `worker/cron-trigger.js`, `worker/wrangler.toml` | **ตัวตั้งเวลาหลัก**: Cloudflare Worker cron (08:37 / 09:13 / 12:47 / 18:33 จ–ศ) กด Run workflow พร้อม `mode` แทน cron ของ GitHub ที่ไม่ยิง · secret `GH_TOKEN` อยู่ใน Cloudflare เท่านั้น |
| `.github/workflows/tests.yml` | รัน `pytest tests` ทุก push ที่แตะโค้ด (ไม่รันกับ commit ข้อมูลของ bot) |
| `tests/` | `golden.py` (รันสูตรซ้ำกับสแกนจริงวันที่ 2026-12-14), `test_regression.py` (ผลหุ้น/กลุ่ม/ข้อความ LINE ต้องตรงเดิม), `test_web_smoke.py` (build เว็บ, หน้าลูกค้า/admin, ปุ่ม ☆, สูตรเว็บ = Python), `expected_line_2026-12-14.txt` |
| `.gitignore` | ไม่ commit `_site/` และไฟล์ cache |
| `AGENTS.md` | กฎและบริบทสำหรับ AI ที่มาช่วยงาน (Claude / ChatGPT / Codex) |
| `PROTOCOL.md` | ขั้นตอนเปลี่ยนแปลงระบบ: ระดับความเสี่ยง L0–L4, ทดสอบ, backtest gate, shadow mode, rollback |
| `ARCHITECTURE.md` | โครงสร้างเป้าหมาย, data contract, วิธีเพิ่มหน้าใหม่, ขีดจำกัดบริการ, แผนย้าย A–J |
| `update_set.yml` (root) | สำเนาเก่า ไม่ได้ใช้ |
| `_redirects` | Cloudflare Pages: `/admin/` → แสดง index.html (โหมดผู้ดูแล) |

Secrets ใน GitHub: `LINE_CHANNEL_TOKEN`, `LINE_TARGET_ID` (กลุ่มลูกค้า), `LINE_OWNER_ID` (LINE ส่วนตัวเจ้าของ — รับแจ้งระบบพัง)

---

## 3. ข้อมูลที่เก็บต่อหุ้น (data.json)

| field | ความหมาย |
|---|---|
| `nvdrNet` | NVDR ซื้อสุทธิ (หุ้น) |
| `nvdrPct` | % มูลค่า NVDR เทียบมูลค่าซื้อขายรวม |
| `nvdrValueM` | NVDR สุทธิเป็น **ล้านบาท** (ประมาณ = nvdrNet × ราคาปิด) |
| `shortVol` / `shortPct` | ปริมาณ Short วันนั้น / % มูลค่า Short เทียบมูลค่าซื้อขายวันนั้น (**S**) |
| `shortOutVol` / `shortOutPct` | **Short คงค้าง** ณ สิ้นวัน / % ของหุ้นชำระแล้ว (**SI = Short Interest**) |
| `daysToCover` | **DTC** = shortOutVol ÷ วอลุ่มเฉลี่ย 20 วัน |
| `close`, `chgPct`, `volume`, `volRatio`, `avgVol20`, `tradeValueM` | ราคา/วอลุ่มจาก Yahoo |
| `nvdrStreak` | NVDR ซื้อสุทธิติดต่อกันกี่วัน |
| `nvdr5`, `nvdr5ValueM` | NVDR สะสม 5 วัน (หุ้น / ล้านบาท) |
| `shortFadeStreak`, `fadeFromOutPct` | Short คงค้างลดลงติดกันกี่วัน / SI ณ วันเริ่มลด |
| `eligible` | false = warrant/DR/-F/-R/-P หรือมูลค่าซื้อขาย < เกณฑ์ (ไม่เข้ากลุ่มใด) |
| `tags`, `newTags`, `confirmed` | กลุ่มที่เข้า / เพิ่งเข้าวันนี้ (🆕) / ราคา+วอลุ่มยืนยัน (✅) |
| `live` = `{price, chgPct, date}` | ราคาล่าสุดจาก Yahoo (อัปเดตทุกรอบ รวมรอบเที่ยง) · ระดับไฟล์: `live_at` = เวลาที่ดึง |

---

## 4. สูตรสแกน 5 กลุ่ม (ค่าเริ่มต้นใน config.json)

หน่วย `...M` = **ล้านบาท** (ถ้าดึงราคาไม่ได้ ระบบใช้ `shareFallback` เป็นล้านหุ้นแทน)

| กลุ่ม | เงื่อนไข | เรียงลำดับ |
|---|---|---|
| 🚀 **Short Covering Rebound** | S ≥ 5% **และ** NVDR > +10M฿ | ✅ ก่อน → DTC สูง → NVDR มาก |
| 💎 **Smart Money Accum** | NVDR > +20M฿ **และ** S < 5% | ✅ ก่อน → NVDR มาก |
| 📈 **Multi-day Flow** | NVDR ซื้อติดกัน ≥ 3 วัน **และ** NVDR 5 วัน > +50M฿ | NVDR 5 วัน |
| 📉 **Short ลดต่อเนื่อง** | Short คงค้างลดลงติดกัน ≥ 3 วัน จาก SI ≥ 0.3% | จำนวนวันที่ลด |
| ⚠️ **Heavy Distribution** | NVDR < −20M฿ **และ** S ≥ 8% | NVDR ขายมากสุด |

- ✅ **ยืนยันราคา**: ราคาปิดบวก และวอลุ่ม ≥ 1.0× ค่าเฉลี่ย 5 วัน (`confirmVolRatio`)
- กรองสภาพคล่อง: มูลค่าซื้อขาย ≥ 5M฿ (`minTradeValueM`)
- สูตรหลายวัน (Flow / Short ลด) เริ่มแสดงเมื่อมีประวัติ ≥ 3 วัน
- **เกณฑ์ทั้งหมดยังไม่ผ่าน backtest** — เป็นค่าตั้งต้น

**แก้เกณฑ์:** แก้ `config.json` (มีปุ่ม "แก้เกณฑ์ LINE" ในโหมดผู้ดูแล) · ช่องปรับเกณฑ์บนหน้าเว็บเป็นการทดลองดูเท่านั้น ไม่มีผลกับ LINE

---

## 5. LINE

- `config.json → lineFormat`: `"text"` (ค่าปัจจุบัน · ข้อความตัวอักษร **แชร์ต่อได้**) | `"flex"` (การ์ดสี แชร์ต่อไม่ได้) | `"both"`
- `lineTopN`: แสดงกี่ตัวต่อกลุ่ม (5)
- ไม่ส่งซ้ำถ้าวันที่ข้อมูลเดิมเคยส่งแล้ว (`alerted_date` ใน data.json) · ส่งซ้ำได้ด้วย Run workflow + ติ๊ก `force_alert`
- ถ้าสแกนพัง → ส่ง "❗ … ล้มเหลว" เข้า **LINE ส่วนตัวเจ้าของ** (secret `LINE_OWNER_ID`) ทุกรอบ รวมรอบ 12:47/18:33 · **ไม่เข้ากลุ่มลูกค้า** (15 ธ.ค.)
- ทดสอบช่องเจ้าของ: Run workflow → ติ๊ก `test_owner_alert` (ส่งข้อความทดสอบหาเจ้าของอย่างเดียว ไม่สแกน)
- สวิตช์ (`pipeline/run.py`): `NO_ALERT=true` (ไม่ส่ง LINE) · `PRICE_ONLY=true` (อัปเดตราคาอย่างเดียว) · `FORCE_ALERT=1` (ส่งซ้ำ)
- ท้ายข้อความมีคำอธิบาย S / SI / DTC + "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน | ผู้จัดทำอาจมีสถานะในหลักทรัพย์ที่กล่าวถึง"
- ลิงก์ในข้อความ = `DASHBOARD_URL` ใน `pipeline/common.py` (ตอนนี้ `https://ledgerobscura.com/`)

---

## 6. Dashboard

- **โหมดลูกค้า** (ค่าเริ่มต้น): ไม่มีปุ่มตั้งค่า/นำเข้า, มี disclaimer ท้ายหน้า
- **โหมดผู้ดูแล** `/admin/`: ปรับเกณฑ์ทดลอง, นำเข้า CSV/JSON, ปุ่มแก้ config, แก้ Watchlist
  - index.html ตรวจ path `/admin/` (ไม่รับ `?admin=1` แล้ว) · ไฟล์ข้อมูลโหลดผ่านตัวแปร `BASE`
  - ล็อกด้วย Cloudflare Access (app "Ledger Obscura Admin", policy "Admin only" = nopakun01@gmail.com, session 24 ชม.) ทั้ง ledgerobscura.com/admin และ ledger-obscura.pages.dev/admin
  - GitHub Pages ไม่มีหน้า /admin/ (ไม่รองรับ _redirects)
- **★ Watchlist ของฉัน** (ลูกค้า): กด ☆ หน้าชื่อหุ้น (การ์ด/ตาราง) แบบ TradingView · เก็บใน localStorage `lo_my_watch` ของเบราว์เซอร์นั้น · ไม่เข้า LINE · มีปุ่มกรอง "★ Watchlist ของฉัน"
- ตารางรวมมีคอลัมน์ **ราคาล่าสุด** (เรียงตาม % ได้) · แถบบนแสดง "ราคาล่าสุด <เวลา>"
- **Watchlist ผู้จัดทำ** (`watchlist.txt`, ใช้ใน LINE): แสดงเฉพาะ `/admin/` · ลูกค้าไม่เห็น
- **แก้ Watchlist ผู้จัดทำ**: `/admin/` → การ์ด Watchlist ผู้จัดทำ → ✏️ แก้ไข → เพิ่ม/✕ ลบ → 💾 บันทึก
  - ครั้งแรกต่อเครื่องต้องใส่ GitHub fine-grained token (เฉพาะ repo ledger-obscura, Contents: Read and write) เก็บใน localStorage ของเบราว์เซอร์นั้น
  - หรือแก้ไฟล์ `watchlist.txt` ใน GitHub ตรง ๆ

---

## 7. โฮสติ้ง / โดเมน

| รายการ | สถานะ |
|---|---|
| โดเมน `ledgerobscura.com` | จดผ่าน Cloudflare Registrar 14 ธ.ค. 2569 · หมดอายุ 14 ธ.ค. 2027 · ต่ออายุอัตโนมัติ $11.17/ปี |
| Cloudflare Pages `ledger-obscura` | เชื่อม GitHub repo (สิทธิ์เฉพาะ repo นี้) · build command `bash scripts/build_site.sh` · output = `_site` (เผยแพร่เฉพาะไฟล์สาธารณะ — ตั้ง 15 ธ.ค.) |
| Custom domain | ledgerobscura.com ใช้งานได้แล้ว (14 ธ.ค.) |
| Cloudflare Zero Trust | แพ็กเกจ Free ($0, ≤50 users) · team `restless-salad-7aba` · บัตรลงท้าย 1167 อนุญาตตัดเงินถ้าใช้เกินโควตาฟรี |
| Cloudflare Web Analytics | เปิดแล้ว (เริ่มนับหลัง deploy ถัดไป) · ดูที่ Workers & Pages → ledger-obscura → Metrics |
| GitHub Pages | ยังเปิดอยู่ (repo ยังเป็น public) · ข้อความ LINE 14 ธ.ค. 15:30/15:46 ยังลิงก์ไป github.io |

ค่าใช้จ่าย: โดเมน ~$11/ปี · Pages ฟรี (500 builds/เดือน) · Access ฟรี ≤ 50 คน

---

## 8. ข้อจำกัด / สิ่งที่ต้องระวัง

1. **สิทธิ์ข้อมูล**: เผยแพร่ข้อมูล SET/Yahoo ต่อ อาจต้องมี data license — ควรเช็กเงื่อนไข SET และ compliance ต้นสังกัด (ผู้จัดทำมีใบอนุญาตผู้แนะนำการลงทุน, ไม่เก็บเงินลูกค้า)
2. **พึ่งหน้าเว็บ SET**: SET เปลี่ยน layout → สแกนพัง (มีแจ้งเตือน LINE) · มีตัวเช็ก % > 100 และ NVDR < 50 แถว = error
3. **yfinance** ไม่ใช่ API ทางการ อาจพัง/ถูกจำกัด → ระบบ fallback เป็นเกณฑ์จำนวนหุ้น
4. **% Short (S)** เป็นค่ารายวัน แกว่งมาก · **SI/DTC** มีความหมายมากกว่าสำหรับ short squeeze
5. **NVDR ≠ เงินต่างชาติทั้งหมด** · มูลค่าบาทเป็นค่าประมาณ
6. **Repo public**: โค้ด/ประวัติเปิดดูได้ที่ GitHub และ github.io · ✅ ledgerobscura.com เผยแพร่เฉพาะ `index.html, data.json, config.json, watchlist.txt, _redirects` แล้ว (15 ธ.ค.) — ไฟล์อื่นได้หน้า index แทน
7. **โควตา LINE OA** นับตามจำนวนผู้รับ — กลุ่มใหญ่กินโควตาเร็ว
8. GitHub Actions แจ้งเตือน Node.js 20 deprecation → ต้องอัปเดต actions ในอนาคต
9. CDN ภายนอก (Tailwind/Chart.js/Lucide) ล่ม = หน้าเว็บเพี้ยน; สคริปต์ CDN เข้าถึง token ใน localStorage ได้

---

## 9. งานที่ค้าง (ทำต่อ 15 ธ.ค.)

1. [x] 15 ธ.ค.: cron 08:30 ไม่ทำงาน → รันมือ, LINE ส่งแล้ว (status 200) · ย้าย cron ไป 08:37 + สำรอง 09:13 → **เช็ก 16 ธ.ค. ว่ามีรอบ "schedule" ขึ้นใน Actions** ถ้ายังไม่มี → ใช้ Cloudflare Worker cron เรียก workflow_dispatch แทน
   - 15 ธ.ค. บ่าย: ตรวจแล้ว workflow **ไม่เคยมีรอบ `schedule` เลย** (09:13 และ 12:47 วันนี้ไม่รัน · 12 รอบที่ผ่านมาเป็นกดมือทั้งหมด) → ทำ Cloudflare Worker cron (`worker/`) เป็นตัวกด `workflow_dispatch` + ช่อง `mode` ใน workflow · cron GitHub เก็บไว้เป็นสำรอง
   - 15 ธ.ค. เย็น: Worker `ledger-obscura-cron` deploy แล้ว + cron 4 รอบ + secret `GH_TOKEN` (fine-grained token ชื่อ `ledger-obscura-cron`, เฉพาะ repo นี้, Actions read/write) · **token หมดอายุ 14 ธ.ค. 2570 → ก่อนวันนั้นสร้างใหม่แล้ววางทับใน Cloudflare → Worker → Settings → Variables and secrets**
   - รอบแรกที่ Worker ยิงจริง: 18:33 วันที่ 15 ธ.ค. (evening, ไม่ส่ง LINE) → เช็กว่ามีรอบ `workflow_dispatch` ใหม่ขึ้นใน Actions
1b. [ ] เช็กรอบ 12:47 แรก: 15 ธ.ค. ไม่รัน (ดูข้อบน) → เช็กใหม่ 16 ธ.ค. หลัง Worker ทำงาน: `live.date` เป็นวันนี้และราคาขยับ
1c. [x] หัวเว็บเดิมเขียน "อัปเดตอัตโนมัติทุกเช้าวันทำการ 08:30 น." → แก้ให้ตรงตารางรันใหม่แล้ว (15 ธ.ค.)
2. [x] **ปิดช่องโหว่ไฟล์เปิดสาธารณะ** (15 ธ.ค.): ใช้ `scripts/build_site.sh` คัดเฉพาะไฟล์สาธารณะไป `_site/` + Pages output = `_site` · ตรวจแล้ว /scanner.py, /history/..., /README.md ไม่เปิดเผย · /admin/ ยังติด Cloudflare Access (บันทึกเดิมด้านล่างเก็บไว้อ้างอิง)
   - ไฟล์ที่ต้องอยู่ใน site/: `index.html`, `data.json`, `config.json`, `watchlist.txt`, `_redirects`
   - วิธีที่ง่าย: ให้ workflow คัดลอกไฟล์เหล่านี้ไป `site/` (หรือใช้ build command `mkdir -p site && cp index.html data.json config.json watchlist.txt _redirects site/` + output `site`) — scanner.py ยังเขียน data.json ที่ root ได้
   - หลังแก้ ทดสอบว่า ledgerobscura.com/scanner.py, /history/... ได้ 404
3. [ ] อีก 2–3 วัน (ให้ลูกค้าคุ้นลิงก์ใหม่): เปลี่ยน repo เป็น private → GitHub Pages ปิดเอง (ถามเจ้าของก่อน)
4. [ ] เริ่ม Phase 1: เช็กช่อง "Select Date" บนหน้า NVDR/Short ของ SET ว่า backfill ได้ไหม

---

## 10. Roadmap

**Phase 1 — Backfill + เสถียรภาพ**
- เช็กว่าช่อง "Select Date" บนหน้า NVDR/Short ของ SET ดึงข้อมูลย้อนหลังได้ไหม → backfill 3–6 เดือน
- กลุ่มใหม่ **Short Squeeze Watch** (DTC สูง + SI เริ่มลด) — เช่น BTS DTC 10.7 วัน
- อัปเดต actions (Node 20), ย้ายสคริปต์ CDN มาไว้ใน repo

**Phase 2 — Backtest**
- ผลตอบแทน 1/5/20 วันหลังเข้าแต่ละกลุ่ม เทียบ SET index → ปรับเกณฑ์
- หน้า "ผลย้อนหลังของสัญญาณ" บนเว็บ

**Phase 3 — วิเคราะห์ลึก**
- หน้ารายหุ้น (กราฟ NVDR สะสม / SI / DTC / ราคา 60 วัน)
- Sector Flow, ภาพรวมตลาด, ป้าย SET50/100/mai

**Phase 4 — ลูกค้า/คอนเทนต์**
- ~~Watchlist ส่วนตัวของลูกค้า (localStorage)~~ ✅ 15 ธ.ค., สรุปรายสัปดาห์, PWA
- งานดีไซน์ (ChatGPT/Codex): โลโก้, favicon, ภาพ OG แชร์ลิงก์ — ดู `AGENTS.md`
- ภาพสรุปอัตโนมัติสำหรับเพจ, Cloudflare Access ล็อกหน้าผู้ดูแล, บอท LINE (Workers)

---

## 11. วิธีทำงานต่อในแชต AI ใหม่

> อ่าน AGENTS.md และ README.md ใน https://github.com/nopakun01-afk/ledger-obscura แล้วทำ [งานที่ต้องการ] ต่อ

ใช้ได้ทั้ง Claude, ChatGPT และ Codex · ทำเสร็จแล้วเพิ่มบรรทัดในข้อ 12

**หมายเหตุการแก้โค้ด:** ตั้งแต่ 15 ธ.ค. Claude Desktop push ได้เอง (Git + GitHub CLI ล็อกอินบัญชีเจ้าของในเครื่อง) → แก้ในเครื่อง, รัน `python -m pytest -v tests`, commit เล็ก ๆ, push เข้า `main` · วิธีเดิมผ่าน GitHub editor ใน Chrome (ด้านล่าง) ยังใช้ได้
(เทคนิค: ใส่เนื้อหาผ่าน CodeMirror view `document.querySelector('.cm-content').cmTile.view.dispatch(...)` แล้วตรวจ SHA-256 ให้ตรงก่อน commit)

**ขยายระบบในอนาคต:** โครงสร้าง JSON + Actions รับ backtest หลายปี / หน้ารายหุ้น / ผู้เข้าชมจำนวนมากได้ · ถ้าต้องการ real-time, บัญชีลูกค้ารายคน, บอท LINE ถามตอบ → เพิ่ม Cloudflare D1 + Workers

---

## 12. บันทึกการเปลี่ยนแปลง

| วันที่ | ใคร | เปลี่ยนอะไร |
|---|---|---|
| 15 ธ.ค. 2569 | Claude | cron 08:37 + สำรอง 09:13 (เดิม 08:30 ไม่รัน) · `update_set.yml` |
| 15 ธ.ค. 2569 | Claude | รอบเย็น 18:33 ไม่ส่ง LINE (`NO_ALERT`) · `scanner.py`, `update_set.yml` |
| 15 ธ.ค. 2569 | Claude | ปุ่ม ☆ + Watchlist ของฉัน (localStorage) · ซ่อน Watchlist ผู้จัดทำจากลูกค้า · `index.html` |
| 15 ธ.ค. 2569 | Claude | ราคาล่าสุด (`live`) + รอบเที่ยง 12:47 `PRICE_ONLY` · `scanner.py`, `index.html`, `update_set.yml` |
| 15 ธ.ค. 2569 | Claude | เพิ่ม `AGENTS.md` สำหรับทำงานร่วมกับ ChatGPT/Codex · อัปเดต README |
| 15 ธ.ค. 2569 | Claude | เพิ่ม `PROTOCOL.md` (ขั้นตอนกันสูตรพัง) · อ้างอิงใน AGENTS.md / README |
| 15 ธ.ค. 2569 | Claude | เพิ่ม `ARCHITECTURE.md` (โครงสร้าง + data contract + วิธีเพิ่มหน้า + แผน A–J) |
| 15 ธ.ค. 2569 | Claude | ขั้น A: `scripts/build_site.sh` + Cloudflare Pages build → `_site` · เว็บเผยแพร่เฉพาะไฟล์สาธารณะ |
| 15 ธ.ค. 2569 | Claude | ขั้น B: เก็บข้อมูลดิบ SET ที่ `data/raw/` + `schemaVersion: 1` / `formulaVersion: v1.0` ใน data.json, history, config · `scanner.py`, `config.json`, workflow |
| 15 ธ.ค. 2569 | Claude | ขั้น C: แจ้งระบบพังเข้า LINE ส่วนตัวเจ้าของ (`LINE_OWNER_ID`) ไม่เข้ากลุ่มลูกค้า + ปุ่มทดสอบ `test_owner_alert` · `scanner.py`, workflow |
| 15 ธ.ค. 2569 | Claude | ขั้น D: regression test (golden 2026-12-14 + ข้อความ LINE) + smoke test เว็บ + workflow `tests.yml` รันทุก push ที่แตะโค้ด (Tests #1 เขียว) · `tests/`, `.github/workflows/tests.yml`, `.gitignore` |
| 15 ธ.ค. 2569 | Claude | หัวเว็บ: เวลาอัปเดตตรงตารางรันใหม่ (08:40 / 12:50 / 18:35 โดยประมาณ แทน 08:30) · `index.html` |
| 15 ธ.ค. 2569 | Claude | ขั้น E: แยก `scanner.py` → `pipeline/` (fetch/validate/features/signals/publish/notify/run) · `scanner.py` เหลือเป็นตัวเรียก · ไม่เปลี่ยนผล: pytest ผ่าน + `run()` เก่า/ใหม่ให้ data.json, history, ข้อความ LINE ตรงกันทุกไบต์ · `tests.yml` รันเมื่อแก้ `pipeline/` ด้วย · `pipeline/`, `scanner.py`, `.github/workflows/tests.yml`, docs |
| 15 ธ.ค. 2569 | Claude | ตัวตั้งเวลา: cron ของ GitHub ไม่เคยยิง → Cloudflare Worker cron กด `workflow_dispatch` (`worker/`) · workflow มีช่อง `mode` (scan / price_only / evening) + checkout `main` ล่าสุด (รอบซ้ำเห็น `alerted_date` ไม่ส่ง LINE ซ้ำ) · เวลา/เนื้อหา/ผู้รับ LINE เหมือนเดิม · `update_set.yml`, `worker/` |
| 15 ธ.ค. 2569 | Claude + เจ้าของ | เปิดใช้ Worker `ledger-obscura-cron` บน Cloudflare: deploy โค้ด + cron 4 รอบ (MON-FRI) + secret `GH_TOKEN` (fine-grained, เฉพาะ repo นี้, Actions read/write, **หมดอายุ 14 ธ.ค. 2570**) · เจ้าของวาง token เอง · รอบแรก 18:33 คืนนี้ · README ข้อ 9 |
| 15 ธ.ค. 2569 | Claude | ขั้น F: หน้าเว็บแสดง `tags` / `confirmed` จาก data.json (ผลเดียวกับ LINE) แทนคำนวณสูตรเอง · สำเนาสูตรเหลือเฉพาะแถบทดลองเกณฑ์ใน /admin/ (`trialClassify`) · แยกของกลางไป `shared/common.js` (footer + disclaimer ด้วย) · เพิ่ม `_template.html` · smoke test เพิ่ม 2 ข้อ (8 ผ่าน) · หน้าตาเดิม · `index.html`, `shared/`, `_template.html`, `tests/test_web_smoke.py`, docs |
| 15 ธ.ค. 2569 | ChatGPT/Codex | UI V2.1 Research Desk (L1) · ปรับ layout, responsive, Dark/Light, ตัวเลือกกลุ่ม, แยกช่วงเวลา scan/ราคาล่าสุด · รักษา Step F, scanner/LINE, ข้อมูล, สูตร, admin guard, shared helper และ Watchlist เดิม · `index.html` · ทดสอบ Preview ก่อน release |
| 15 ธ.ค. 2569 | ChatGPT/Codex | L1 เพิ่มตัวเลือกขนาดตัวอักษรบน Research Desk 3 ระดับ (100% / 115% / 135%) · ค่าเริ่มต้น 115% · จำค่าในเบราว์เซอร์ `lo_text_size` · คง scanner, LINE, สูตรและข้อมูลเดิม · `index.html`, docs, smoke test |
| 17 ธ.ค. 2569 | ChatGPT/Codex | Phase 2A: Quant Lab offline staging + source audit (L2 research preparation, source-only ไม่เปิดใช้งาน production) · 3,044 observations จาก snapshot จริง · 11 unit tests ผ่าน · ยังไม่ backfill 6 เดือน/ยังไม่รับรองสิทธิ์และวันที่ NVDR · ไม่แตะ scanner/สูตร/LINE/production data · `quantlab/`, `QUANT_PHASE2A.md`, `AGENTS.md`, `.gitignore` |
| 17 ธ.ค. 2569 | ChatGPT/Codex | Phase 2B: private SQLite warehouse + content-addressed vintage archive + exact-date as-of panel + optional calendar/instrument master (L2 research preparation, source-only ไม่เปิดใช้งาน production) · 3,044 observations; 1,082 symbol-day keys, ครบทั้ง 3 sources = 0 · 22 unit tests ผ่าน · ไม่แตะ scanner/สูตร/LINE/production data · `quantlab/warehouse.py`, `quantlab/phase2a.py`, tests, docs |
| 17 ธ.ค. 2569 | ChatGPT/Codex | ยืนยัน GitHub numfcx มีสิทธิ์ Repo Write แต่ ChatGPT Integration ตอบ 403 (สร้าง tree/branch ไม่ได้) · ยังไม่ merge; ส่งต่อ Desktop Codex เพื่อรวม source-only Phase 2A–2B · ตรวจ 22 tests และ public build ไม่เผยแพร่ quantlab/ หรือ Markdown · ไม่รัน scanner/ส่ง LINE · งานถัดไปตรวจ historical export และ backfill 6 เดือน |
| 17 ธ.ค. 2569 | ChatGPT/Codex | Apply cumulative 2A–2B patch ใน checkout local ที่ตรวจ SHA ตรง main จริง · 22 unit tests PASS + 3 offline golden assertions (stocks/buckets/LINE) PASS · full pytest ไม่ได้รัน (dependency ไม่ครบ) · public build ผ่าน/ไฟล์ public เดิม hash ตรง main · source-only local commit พร้อมส่งต่อ; Git push ล้มเหลวที่ SSL certificate trust, ยังไม่แก้ GitHub main · อัปเดต QUANT_PHASE2B.md และ AGENTS.md |
| 17 ธ.ค. 2569 | ChatGPT/Codex | เชื่อม GitHub owner `nopakun01-afk` ใหม่ ตรวจสิทธิ์ admin/write และ GitHub รับ exact prepared Phase 2A–2B tree สำเร็จ · รัน 22 Quant Lab tests ซ้ำ PASS, audit 3,044 observations / backtest_ready=false · source-only integration (เมื่อบันทึกนี้อยู่ใน main ถือว่ารวมโค้ดแล้ว ไม่ใช่เปิด production) · คง Scanner/สูตร/LINE/ข้อมูล/เว็บเดิม · AGENTS.md, QUANT_PHASE2A.md, QUANT_PHASE2B.md; ดู CI ที่ PR |

| 17 ธ.ค. 2569 | ChatGPT/Codex | Checkpoint L0: Phase 2A–2B merge เข้า main `4a6bff1` (PR #3; 22 unit tests และ GitHub Tests ผ่าน) · Phase 2C.1 ยังไม่เริ่มตามคำสั่งพักของเจ้าของ · บันทึกแผนทดสอบแหล่งข้อมูลย้อนหลังและการสะสมต่อเนื่องใน `QUANT_PHASE2C.md` · แก้ MD เท่านั้น ไม่เปลี่ยน scanner/สูตร/LINE/เว็บ/ข้อมูล |

| 17 ธ.ค. 2569 | ChatGPT/Codex | L0 Phase 2C.1 resumed: official SET source discovery + initial read-only pilot; 7 files / 3 sessions / 3,044 observations / 0 validated complete keys, NVDR live page As of observed, raw header date gap, SI revision risk และข้อจำกัดสิทธิ์ · data gate NOT PASSED · แผน private forward capture/backfill; ยังไม่ซื้อ/ไม่ bulk/ไม่ backtest/schedule · QUANT_PHASE2C.md, AGENTS.md, README.md; ไม่แก้ production |

| 17 ธ.ค. 2569 | ChatGPT/Codex | Phase 2C.2 L2 research preparation: private manual forward capture + checksum manifests + exact-date readiness / optional next-session decision cutoff · source-only, ไม่เปิด automated acquisition · 13 synthetic unit tests + 22 เดิม PASS (35 underlying unit tests; 10 pytest checks PASS, run 50018117996; merge `78f2962`, PR #4) · backtest_ready=false · `quantlab/forward.py`, `quantlab/tests/test_forward.py`, `tests/test_quantlab_research.py`, docs · ไม่แก้ Scanner/LINE/formula/production/workflow |

| 17 ธ.ค. 2569 | ChatGPT/Codex | L0: สร้าง private Google Sheets staging (8 tabs, owner-only verified, header/formula readback) เพื่อเดิน Backfill/Forward Collection คู่ขนาน · input tabs ว่าง, ยังไม่ auto-fetch/import market rows หรือ certify backtest · schema/next steps ใน QUANT_PHASE2C.md; ไม่มี Sheet ID/credential ใน repo · ไม่แก้ production |

| 17 ธ.ค. 2569 | ChatGPT/Codex | L0 actual pilot: SET public NVDR selectable ~1 month (16 Nov–15 Dec) · 6 XLSX exports on 3 matching dates · 2,137 flow rows + 3 PTT web OHLCV samples in owner-only Sheet, readback 0 mismatches, PTT 3/3 candidate joins (late vintage) · XLSX style issue/two-tier header/short pct fraction documented · no backtest certification/automation/production change · QUANT_PHASE2C.md |

| 17 ธ.ค. 2569 | ChatGPT/Codex | Phase 2C.3 L2 research: read-only SET OOXML adapter + private Sheet-to-original bridge · actual 2,137 matched flow observations/6 manifests private SQLite, repeat idempotent, 3 PTT web price rows quarantined · 48 local research tests PASS, 10 pytest checks PASS in GitHub run 50025627006; PR #5 merge `ff8f0e2` · backtest_ready=false · `quantlab/set_export.py`, `quantlab/sheets_bridge.py`, research tests/docs · no network/schedule/production data/Scanner/LINE/formulas/workflow/web changes |

| 17 ธ.ค. 2569 | ChatGPT/Codex | L0 checkpoint: Phase 2C.3 COMPLETE (PR #5 / 48 research tests + 10 pytest checks PASS / 2,137 private observations) · Phase 2C.4 PAUSED/NOT STARTED ตามคำสั่งเจ้าของ กลับมาต่อ 18 ธ.ค. · resume checklist ใน QUANT_PHASE2C.md · data gate NOT PASSED; ไม่เปลี่ยน production/เปิด schedule |

เอกสารส่งต่องาน Quant Lab: [QUANT_PHASE2A.md](QUANT_PHASE2A.md) · [QUANT_PHASE2B.md](QUANT_PHASE2B.md) · [QUANT_PHASE2C.md](QUANT_PHASE2C.md)
