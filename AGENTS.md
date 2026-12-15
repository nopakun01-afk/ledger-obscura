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
