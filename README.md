# Day Trader Homeroom

ศูนย์ควบคุม **Day Trader Homeroom** โทนดาร์กกลาสฟิวเจอร์ริสติก เชื่อมต่อ 3 ห้องเทรดที่แยก Git repository กันเด็ดขาด โดยคงกฎ **Paper Trading เป็นค่าเริ่มต้น** และ **ไม่มีออเดอร์ใดส่งออกอัตโนมัติ** (ต้องผ่าน `/trader-risk` `PASS` และพิมพ์ `yes` ยืนยันทุกครั้ง)

## โครงสร้างทั้ง 3 ห้อง (แยก Repo อิสระ)
1. **หุ้นสหรัฐ (`#stocks` + `#directory` 5,904 ตัว):** [`paemeekorn2540-bit/day-trader-skill`](https://github.com/paemeekorn2540-bit/day-trader-skill) — ใช้ 11 สกิลต้นฉบับ 100% ไม่แก้ไข
2. **Bitcoin (`#bitcoin`):** [`paemeekorn2540-bit/day-trader-bitcoin`](https://github.com/paemeekorn2540-bit/day-trader-bitcoin) — 9 สกิลต้นฉบับ + แทน 2 สกิล (`trader-whale`, `trader-btc-analyst`) + ตั้งค่า IC Markets (cTrader Demo default)
3. **ทองคำ CFD (`#gold`):** [`paemeekorn2540-bit/day-trader-gold-cfd`](https://github.com/paemeekorn2540-bit/day-trader-gold-cfd) — 9 สกิลต้นฉบับ + แทน 2 สกิล (`trader-gold-whale`, `trader-gold-analyst`) + ตั้งค่า IC Markets (cTrader Demo default)

## วิธีรันบนเครื่อง PC (Python 3.8+ ไม่ต้องลงแพ็กเกจเพิ่ม)
```bash
git clone https://github.com/paemeekorn2540-bit/day-trader-homeroom.git
git clone https://github.com/paemeekorn2540-bit/day-trader-skill.git
git clone https://github.com/paemeekorn2540-bit/day-trader-bitcoin.git
git clone https://github.com/paemeekorn2540-bit/day-trader-gold-cfd.git

cd day-trader-homeroom
python3 server.py
# เปิดเบราว์เซอร์ไปที่ http://localhost:8765/#stocks
```

> **หมายเหตุความปลอดภัย:** ซอฟต์แวร์นี้อ่านข้อมูลสาธารณะและคำนวณตัวเลขเพื่อประกอบการตัดสินใจเท่านั้น ไม่ใช่คำแนะนำการลงทุน และห้ามเก็บคีย์ API หรือรหัสผ่านไว้ในโค้ด
