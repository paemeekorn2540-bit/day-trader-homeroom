# คู่มือการใช้งานฉบับสมบูรณ์ — Day Trader Homeroom

> **หมายเหตุความปลอดภัย:** ซอฟต์แวร์นี้ดึงข้อมูลสาธารณะและคำนวณตัวเลขเพื่อประกอบการตัดสินใจเท่านั้น ไม่ใช่คำแนะนำการลงทุน · **Paper Trading (`"paper": true`) เป็นค่าเริ่มต้น** และ **ไม่มีออเดอร์ใดส่งออกไปเอง** ต้องผ่าน `/trader-risk` `PASS` และคุณพิมพ์ `yes` ยืนยันทุกครั้ง

---

## 1. โครงสร้างระบบ (4 Repositories แยกอิสระบน GitHub)

| ห้อง / หน้าที่ | GitHub Repository | รายละเอียด |
| :--- | :--- | :--- |
| **ศูนย์ควบคุมกลาง (Homeroom)** | `https://github.com/paemeekorn2540-bit/day-trader-homeroom` | หน้าเว็บดาร์กกลาส (`Homeroom.html`), เซิร์ฟเวอร์ Python (`server.py`), สคริปต์ตั้งค่า (`env-setup.sh`), คู่มือนี้ (`USER_GUIDE.md`) |
| **ห้องหุ้นสหรัฐ (11 สกิลต้นฉบับ)** | `https://github.com/paemeekorn2540-bit/day-trader-skill` | โค้ดต้นฉบับ 100% ไม่แก้ไข ไม่เพิ่มสกิล — ใช้ข้อมูลฟรีจาก Yahoo Finance, Nasdaq Trader, SEC EDGAR, House Clerk |
| **ห้อง Bitcoin (IC Markets / cTrader)** | `https://github.com/paemeekorn2540-bit/day-trader-bitcoin` | 9 สกิลเทรดต้นฉบับ + เปลี่ยน 2 สกิล: `trader-whale` (แทน Pelosi) และ `trader-btc-analyst` (แทน Earnings Analyst) |
| **ห้องทองคำ CFD / XAUUSD (IC Markets)** | `https://github.com/paemeekorn2540-bit/day-trader-gold-cfd` | 9 สกิลเทรดต้นฉบับ + เปลี่ยน 2 สกิล: `trader-gold-whale` (แทน Pelosi) และ `trader-gold-analyst` (แทน Earnings Analyst) |

---

## 2. วิธีติดตั้งและรันบนเครื่อง PC (Windows / macOS / Linux)

**สิ่งที่ต้องมี:** `Python 3.8+` และ `Git` เท่านั้น (**ไม่ต้อง `pip install` แพ็กเกจใด ๆ เพิ่ม**)

### ขั้นตอนที่ 1 — โคลนทั้ง 4 Repo ไว้ในโฟลเดอร์เดียวกัน
```bash
mkdir daytrade-desk && cd daytrade-desk
git clone https://github.com/paemeekorn2540-bit/day-trader-homeroom.git
git clone https://github.com/paemeekorn2540-bit/day-trader-skill.git
git clone https://github.com/paemeekorn2540-bit/day-trader-bitcoin.git
git clone https://github.com/paemeekorn2540-bit/day-trader-gold-cfd.git
```

### ขั้นตอนที่ 2 — ดาวน์โหลดรายชื่อหุ้นสหรัฐ 5,904 ตัว (ครั้งแรกครั้งเดียว)
```bash
cd day-trader-homeroom
python3 ../day-trader-skill/trader-scanner/scan.py universe --out trader/universe.txt
```
*(บน Windows สามารถใช้ `py -3` แทน `python3` ได้)*

### ขั้นตอนที่ 3 — เปิดเซิร์ฟเวอร์ Homeroom
```bash
python3 server.py
```
จากนั้นเปิดเบราว์เซอร์ไปที่ **`http://localhost:8765/#stocks`**

*(หากต้องการระบุพาธ repo เอง สามารถตั้งตัวแปรแวดล้อม `DAYTRADER_SKILL_REPO`, `DAYTRADER_BTC_REPO`, `DAYTRADER_GOLD_REPO` หรือเปลี่ยนพอร์ตด้วย `HOMEROOM_PORT=8765` และตั้ง `SEC_USER_AGENT="Your Name you@example.com"` สำหรับดึงข้อมูล SEC EDGAR)*

---

## 3. การใช้งานหน้าเว็บ Day Trader Homeroom ทั้ง 5 แท็บ

1. **หน้าหลัก (`#home`)**
   - พิมพ์ชื่อย่อหุ้นสหรัฐในช่องค้นหาด้านบน (เช่น `TSLA`, `NVDA`, `AAPL`) เพื่อกระโดดไปวิเคราะห์ครบ 11 สกิลทันที
   - ดูฟีดแจ้งเตือนรวมจากทั้ง 3 ห้อง พร้อมปุ่มกรองระดับ (`ทั้งหมด`, `ยืนยัน`, `แดง`, `เหลือง`)
   - คลิกเข้าห้องที่ต้องการจากแถบ **Telemetry Quick Jump** หรือการ์ดเลือกห้อง
2. **หุ้นสหรัฐ — 11 สกิล (`#stocks`)**
   - พิมพ์ชื่อหุ้นใดก็ได้จาก 5,904 ตัว พร้อมปรับ **งบพอร์ต ($)**, **ขาดทุนสูงสุด/เทรด ($)**, **กฎ Stop-Loss (`or-mid`, `or-low`, `1%–3%`)**, และ **เป้าทำกำไร (`1R–3R`)** แล้วกด **รันครบ 11 สกิล**
   - ดู **แผง 5-KPI HUD** (ORB Entry, Stop-Loss, Target, Position Size & Max Loss, Time Machine 10K Odds)
   - ดู **กราฟแท่งเทียน 5 นาทีจริง + แท่งวอลุ่ม** (เลื่อนเมาส์บนแท่งเทียนเพื่อดู `O/H/L/C/Vol`) คู่กับ **กราฟ Time Machine 10,000 รอบ**
   - อ่านผลลัพธ์ละเอียดครบ **11 กล่องสกิลต้นฉบับ** ด้านล่าง
3. **รายชื่อหุ้น 5,904 ตัว (`#directory`)**
   - ค้นหาจากชื่อย่อ (Ticker) หรือชื่อบริษัท
   - กรองเฉพาะ **หุ้นติดสแกนเด่น (40 ตัว)** หรือแยกตามรูปแบบกราฟ (`ทะลุ 20 วัน`, `กลับเหนือ MA20`, `ธงขาขึ้น`, `RSI ขายมากเกิน`)
   - กดปุ่ม **วิเคราะห์ 11 สกิล →** ที่หุ้นตัวไหนก็ได้
4. **ห้อง Bitcoin (`#bitcoin`)**
   - แสดงแจ้งเตือนวาฬ 3 ระดับ + เอกสาร SEC `8-K` ล่าสุดของ **Strategy (MSTR)**
   - แผง Analyst ข้อมูลจริง: `BTC-USD` (5 วัน), Spot ETF (`IBIT`, `FBTC`, `GBTC`), และ **Funding Rate (OKX `BTC-USDT-SWAP`)**
   - ปุ่ม **รีเฟรชข้อมูลจริง** และลิงก์เปิด repo `day-trader-bitcoin`
5. **ห้องทองคำ CFD (`#gold`)**
   - แสดงแจ้งเตือนสถาบัน 3 ระดับ + เอกสาร SEC ล่าสุดของ **SPDR Gold Trust (`GLD`)**
   - แผง Analyst ข้อมูลจริง: `COMEX Gold (GC=F)`, `GLD`/`IAU` ETF, และตัวขับเคลื่อนมหภาค **`DXY` (Dollar Index) + `US10Y` (พันธบัตร 10 ปีสหรัฐ)**
6. **ปุ่มสลับธีม (`ธีม: มืด / สว่าง`)** ที่มุมขวาบน

---

## 4. สรุปสกิลทั้ง 11 ตัวของห้องหุ้นสหรัฐ (ต้นฉบับ `day-trader-skill`)

| ลำดับ | คำสั่ง | หน้าที่ |
| :---: | :--- | :--- |
| 1 | `/trader-scanner` | สแกนกราฟรายวัน & Opening-Range Breakout (ORB) หาหุ้นเข้าเงื่อนไข |
| 2 | `/trader-news` | ดึงข่าวล่าสุด 72 ชม. และ % การขยับของราคา |
| 3 | `/trader-entry` | จับจังหวะแท่ง 5 นาทีที่ปิดทะลุกรอบเปิดตลาด 15 นาทีแรก (`triggered` / `waiting` / `expired`) |
| 4 | `/trader-exit` | คำนวณจุดเข้า, Stop-Loss (`or-mid` / `or-low` / `%`), เป้า (`1R–3R`) และเวลาปิด `15:55 ET` |
| 5 | `/trader-timemachine` | จำลองวันเทรด 10,000 รอบจากแท่ง 5 นาทีย้อนหลัง 60 วันจริง + สรุปโอกาสตามจริง |
| 6 | `/trader-budget` | คำนวณจำนวนหุ้นที่เหมาะสมกับงบและเพดานขาดทุนสูงสุดต่อเทรด |
| 7 | `/trader-risk` | ตรวจกฎความเสี่ยงทุกข้อ (ขาดทุนต่อเทรด/ต่อวัน, R:R, เงินสดคงเหลือ) ตอบ `PASS` หรือ `BLOCK` |
| 8 | `/trader-broker` | สร้างตั๋วออเดอร์ภาษาคน (`paper: true`) **ไม่ส่งเองเด็ดขาด** ต้องรอคุณพิมพ์ `yes` |
| 9 | `/trader-alerts` | เช็กเวลาตลาด NYSE, ราคาล่าสุด และสร้างกฎเตือน Stop / Target / ปิดตลาด 15:55 |
| 10 | `/trader-analyst` | อ่านงบการเงินรายไตรมาส XBRL จาก SEC EDGAR (รายได้, YoY%, EPS, Margin) |
| 11 | `/trader-pelosi` | อ่านรายงาน Periodic Transaction Report (PTR) ของสมาชิกสภาสหรัฐจาก House Clerk |

---

## 5. ระบบแจ้งเตือน 3 ระดับ (ห้อง Bitcoin และทองคำ CFD)

- **เหลือง (เฝ้าดู):** มีความเคลื่อนไหวของราคา วอลุ่ม หรือเอกสารที่ควรติดตาม ยังไม่ต้องทำอะไร
- **แดง (เสี่ยงขาย):** แรงขายผิดปกติ วอลุ่มพุ่งแรง หรือมีการเคลื่อนย้ายเข้ากระดานเทรด เตรียมแผนปิดสถานะ
- **ยืนยัน (ขายจริง):** มีหลักฐานเอกสาร SEC ทางการ ยืนยันแล้ว ระบบเตรียมตั๋วปิดสถานะไว้ **รอคุณพิมพ์ `yes` ก่อนเสมอ**

---

## 6. การเชื่อมต่อ IC Markets (cTrader Open API) อย่างปลอดภัย

1. สมัครและสร้างแอปใน **cTrader Open API Portal** (`https://openapi.ctrader.com`) เพื่อรับค่า 4 ตัว:
   - `CTRADER_CLIENT_ID`
   - `CTRADER_CLIENT_SECRET`
   - `CTRADER_ACCESS_TOKEN`
   - `CTRADER_ACCOUNT_ID`
2. **ห้ามวางคีย์ลงในโค้ดหรือ commit ขึ้น GitHub** ให้ตั้งเป็น Environment Variable ในเครื่องเท่านั้น:
   ```bash
   export CTRADER_CLIENT_ID="..."
   export CTRADER_CLIENT_SECRET="..."
   export CTRADER_ACCESS_TOKEN="..."
   export CTRADER_ACCOUNT_ID="..."
   ```
3. ทดสอบการเชื่อมต่อแบบ **อ่านอย่างเดียว (read-only)** ก่อนเสมอ:
   ```bash
   # ทดสอบบัญชี Demo (ค่าเริ่มต้น)
   python3 day-trader-bitcoin/trader-broker/ctrader_check.py --env demo

   # ทดสอบเชื่อมต่อเซิร์ฟเวอร์บัญชีจริง (read-only TLS + ตรวจตัวแปร)
   python3 day-trader-bitcoin/trader-broker/ctrader_check.py --env live
   ```
4. ค่าเริ่มต้นใน `trader-budget/config.example.json` ของทั้งห้อง Bitcoin และทองคำตั้ง `"paper": true` และ `"ctrader_env": "demo"` ไว้เสมอ เพื่อป้องกันการส่งออเดอร์ผิดพลาด

---

## 7. การแก้ไขปัญหาเบื้องต้น
- **เปิดหน้าเว็บแล้วไม่เห็นรายชื่อหุ้น:** รัน `python3 ../day-trader-skill/trader-scanner/scan.py universe --out trader/universe.txt` แล้วรีสตาร์ท `python3 server.py`
- **ตลาดสหรัฐปิด (เสาร์-อาทิตย์ / นอกเวลา NYSE):** ระบบจะดึงข้อมูล **รอบตลาดล่าสุด** มาคำนวณครบ 11 สกิลให้อัตโนมัติ พร้อมติดป้ายสีเหลืองบอกวันที่ของรอบตลาด
- **SEC EDGAR แจ้ง User-Agent:** ตั้ง `export SEC_USER_AGENT="Your Name your@email.com"` ก่อนรัน `server.py`
