# 🤖 บอทแจ้งเตือนสัญญาณเทรด M15 (Gold XAUUSD + Forex + Crypto)

บอทสแกนกราฟ **Timeframe M15** อัตโนมัติทุก 15 นาที ตลอด 24 ชั่วโมง (รันฟรีบน GitHub Actions ไม่ต้องเปิดคอม ไม่ต้องเช่า VPS) และส่งแจ้งเตือนเข้า **Telegram** พร้อมระบุจุดเข้า (**Entry Zone**), **SL**, **TP1**, **TP2** และเหตุผลทางเทคนิค

## ✨ ฟีเจอร์หลัก
- **คู่ที่สแกนค่าเริ่มต้น:** `XAUUSD` (ทองคำ), `GBPUSD`, `BTCUSD` *(ปรับเพิ่ม/ลดได้ผ่าน GitHub Variable `WATCHLIST` เช่น `EURUSD`, `USDJPY`, `ETHUSD`)*
- **กลยุทธ์ M15 Trend-Pullback Confluence (คะแนนเต็ม 100):**
  1. กรองแนวโน้มหลักด้วย **EMA 20 / 50 / 200** (เทรดตามเทรนด์ใหญ่เท่านั้น)
  2. รอจังหวะราคาย่อตัวแตะโซน **EMA 20–50** แล้วดีดกลับ
  3. กรองแรงส่งด้วย **RSI (14)** และ **MACD** (กันการไล่ราคาตอน Overbought/Oversold)
  4. ยืนยันด้วยพฤติกรรมแท่งเทียน (Engulfing / Rejection Wick)
  5. คำนวณ **Entry Zone, SL (อิง Swing + ATR), TP1 (1:1.5R), TP2 (1:2.5R)** อัตโนมัติ
- **กันแจ้งเตือนซ้ำ (Cooldown):** ไม่ส่งซ้ำทิศทางเดิมภายใน 60 นาที
- **ฟรี 100%:** ดึงข้อมูลราคาฟรีอัตโนมัติจาก **Kraken Public API** (`PAXGUSD` ทองคำ Spot, `EURUSD`, `GBPUSD`, `USDJPY`, `BTC`, `ETH`) พร้อมระบบสลับไป **Yahoo Finance** อัตโนมัติ (ไม่ต้องสมัคร API Key) และรองรับ **Twelve Data** (ฟรี 800 ครั้ง/วัน) หากต้องการราคา Spot `XAU/USD` ตรงเป๊ะตามโบรกเกอร์

---

## 🚀 วิธีตั้งค่าให้รันฟรี 24 ชม. บน GitHub Actions (ทำครั้งเดียว 3 นาที)

### ขั้นที่ 1: สร้าง Telegram Bot และเอา Token
1. เปิด Telegram ค้นหา **@BotFather** แล้วกด Start
2. พิมพ์ `/newbot` ตั้งชื่อบอท และตั้ง username (ต้องลงท้ายด้วย `bot`)
3. คัดลอก **HTTP API Token** เก็บไว้ (หน้าตาประมาณ `123456789:ABCdef...`)
4. **สำคัญ:** กดเข้าห้องแชทบอทที่คุณเพิ่งสร้าง แล้วกดปุ่ม **Start** 1 ครั้ง (เพื่อให้บอทส่งข้อความหาคุณได้)

### ขั้นที่ 2: หา Chat ID ของคุณ
1. ค้นหา **@userinfobot** ใน Telegram แล้วกด Start
2. คัดลอกตัวเลข `Id` (เช่น `987654321`) — หรือถ้าจะให้ส่งเข้ากลุ่ม ให้ดึงบอทเข้ากลุ่มแล้วใช้ Chat ID ของกลุ่ม

### ขั้นที่ 3: ใส่ Secret ใน GitHub Repository
1. เข้าหน้า GitHub Repository ของโปรเจกต์นี้
2. ไปที่ **Settings** → **Secrets and variables** → **Actions**
3. กดปุ่ม **New repository secret** แล้วเพิ่ม 2 ตัวนี้:
   - `TELEGRAM_BOT_TOKEN` = วาง Token จาก @BotFather
   - `TELEGRAM_CHAT_ID` = วางเลข Chat ID ของคุณ
   - *(ไม่บังคับ)* `TWELVEDATA_API_KEY` = สมัครฟรีที่ [twelvedata.com](https://twelvedata.com) หากต้องการราคา Spot `XAU/USD` แทน Gold Futures `GC=F`
4. ไปที่แท็บ **Actions** → เลือก **M15 Trading Signal Bot** → กด **Run workflow** → เลือกโหมด `test-telegram` เพื่อทดสอบรับข้อความทันที!

> 💡 **ทิปสายฟรี:** หากตั้ง Repository เป็น **Public** GitHub Actions จะให้รันฟรี **ไม่จำกัดชั่วโมง** ตลอด 24 ชม. (ส่วน Token และ Chat ID ที่เก็บใน Secrets จะถูกซ่อนเป็นความลับ 100% ไม่มีใครมองเห็น)

---

## 🛠️ คำสั่งสำหรับทดสอบในเครื่อง (CLI)

```bash
# ดูสถานะตลาด M15 ปัจจุบัน (Trend, RSI, คะแนนของแต่ละคู่)
python3 main.py --status

# ทดสอบสแกนตลาดจริงโดยยังไม่ส่งเข้า Telegram
python3 main.py --dry-run

# ทดสอบกลยุทธ์ย้อนหลัง (Backtest 30 วันล่าสุด)
python3 main.py --backtest --range 1mo

# ทดสอบส่งข้อความเข้า Telegram
TELEGRAM_BOT_TOKEN="..." TELEGRAM_CHAT_ID="..." python3 main.py --test-telegram
```

---

⚠️ **คำเตือนความเสี่ยง:** บอทนี้เป็นการวิเคราะห์สัญญาณทางเทคนิคอัตโนมัติเพื่อช่วยคัดกรองจังหวะเทรดเท่านั้น ไม่สามารถรับประกันผลกำไรได้ ผู้ใช้งานควรบริหารความเสี่ยง (Money Management) และตั้ง Stop Loss ทุกครั้ง
