# Quant Lab — Phase 2C.1: Data Acquisition Gate
วันที่ 17 ธันวาคม 2569 · **สถานะ: PAUSED / NOT STARTED (เจ้าของขอพัก รอคำสั่ง)**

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
