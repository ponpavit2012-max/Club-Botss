# สรุปงานฟีเจอร์ใหม่ของ IMA TH BOT

วันที่ตรวจล่าสุด: 2026-12-12
สถานะ: พร้อมให้เจ้าของโปรเจกต์ตรวจและอนุมัติก่อน commit/push

## ฟีเจอร์ที่เพิ่ม

1. **Matchday Hub**
   - สร้างโพสต์รวมคู่แข่ง ประเภท เวลา โหมด แผน รายละเอียด และ RSVP
   - ปุ่ม Ready / Unavailable / Cancel
   - แก้ไขและยกเลิก Matchday ได้โดยสตาฟฟ์
   - ตรวจ guild และสิทธิ์ผู้ใช้งาน
   - ปุ่มถาวรอ่านภาษาที่บันทึกไว้หลังบอทรีสตาร์ท

2. **Match Check-in**
   - เปิด/ปิดเช็กอินแยกจาก RSVP เดิม
   - ตรวจสถานะ Matchday และ guild ก่อนบันทึก
   - สรุปรายชื่อผู้เช็กอิน

3. **Training Insights**
   - รายงาน มา / ไม่ว่าง / ไม่แน่ใจ / ไม่ตอบ
   - อ่านข้อมูลเดิมแบบ read-only
   - รองรับช่วงวันและภาษาไทย/English
   - แบ่งหน้า embed เมื่อข้อมูลมาก

4. **Roster Availability**
   - สถานะ Ready / Resting / Away
   - หมดอายุเมื่อถึงเที่ยงคืนตาม `config.TZ`
   - สมาชิกตั้งสถานะของตนเอง; สตาฟฟ์ดูรายการรวมได้
   - แบ่งหน้าเมื่อรายการยาวเกินลิมิต Discord

5. **Backup & Restore**
   - สำรอง SQLite ด้วย SQLite backup API
   - จำกัดไฟล์ภายใน `config.BACKUP_DIR`
   - ป้องกัน path traversal และ symlink escape
   - ตรวจ integrity และ schema ตารางปัจจุบันก่อน restore
   - ต้องยืนยันก่อน restore และสร้าง pre-restore backup

6. **Player of the Week**
   - โหวตแยกจากระบบ MOTM เดิม
   - 2–4 ผู้เข้าชิง, หนึ่งเสียงต่อผู้โหวต และเปลี่ยนเสียงได้
   - ห้ามโหวตตัวเอง
   - ปิดอัตโนมัติและเก็บผลลัพธ์เพื่อประกาศซ้ำหลังรีสตาร์ท
   - ปุ่มถาวรรักษาภาษาของโพสต์

7. **Match Notes**
   - โน้ตแยกจาก `matches.note`
   - ค่าเริ่มต้น staff-only และเลือก public ได้
   - ตรวจสิทธิ์ guild/ผู้เขียน/สตาฟฟ์
   - เก็บ `updated_by` และ `updated_at`
   - แบ่งหน้า embed เมื่อโน้ตยาวหรือมีจำนวนมาก

## ไฟล์หลักที่เพิ่มหรือแก้

- `database.py` — schema และ CRUD ตารางใหม่แบบ additive
- `main.py` — ลงทะเบียน cog ใหม่
- `cogs/matchday.py`
- `cogs/match_checkin.py`
- `cogs/training_insights.py`
- `cogs/availability.py`
- `cogs/player_week.py`
- `cogs/match_notes.py`
- `cogs/backup.py`
- `utils/backup.py`
- `Docs/tests/*.py`
- `tests/test_new_schema.py`

## ผลการตรวจสอบล่าสุด

- `python -m compileall -q .` — ผ่าน
- `git diff --check` — ผ่าน
- `python -m unittest discover -s tests -q` — ผ่าน 3 tests
- `python -m unittest discover -s Docs/tests -q` — ผ่าน 89 tests
- Regression tests for code review findings — ผ่าน 5/5
- Interaction deferral, staff-only cancellation, Discord message limits, atomic result claiming, and backup column validation — ผ่าน
- import cog modules ทั้งหมด 23 modules — ผ่าน
- scan hidden formatting corruption ใน source ใหม่ — ไม่พบ

รวมทั้งหมด: **92 tests ผ่าน**

หมายเหตุ: จำนวนนี้รวม tests เดิม 3 tests และ tests ฟีเจอร์/UX/analytics 89 tests

## งาน UX/analytics รอบล่าสุด

- เพิ่ม helper embed/pagination ใน `utils/feature_ui.py`
- เพิ่ม daily availability board state/control และ `availability-board`
- เพิ่ม mention parser และ UserSelect flow สำหรับ Player of the Week
- เพิ่ม read-only `/club-insights` สำหรับข้อมูล legacy
- เพิ่ม dropdown option builders ใน `utils/selects.py`
- เพิ่ม tests สำหรับ board, legacy analytics, mention parsing และ dropdowns

ผลตรวจรอบล่าสุด: **87 tests ผ่าน** ใน `Docs/tests` และ **3 tests ผ่าน** ใน `tests` (รวม 90 tests)

หมายเหตุ: งาน UX/analytics รอบนี้ยังอยู่ใน working tree และยังไม่ได้ commit/push จนกว่าจะได้รับอนุมัติแยกต่างหาก

ไฟล์หลักที่เพิ่มในรอบนี้:

- `utils/feature_ui.py` — unified embeds/pagination
- `utils/mentions.py` — Player Week mention parsing
- `utils/selects.py` — UserSelect/dropdown helpers
- `cogs/club_insights.py` — read-only legacy analytics
- `Docs/tests/test_availability_board.py`
- `Docs/tests/test_club_insights.py`
- `Docs/tests/test_feature_ui.py`
- `Docs/tests/test_player_week_ui.py`
- `Docs/tests/test_select_assistance.py`
- `Docs/NEXT-UX-DESIGN.md`
- `Docs/superpowers/plans/2026-12-12-next-ux-analytics.md`

สถานะ: **ยังไม่ commit/push**

## จุดที่แก้จาก code review ล่าสุด


- defer interaction ก่อนทำ network send ใน Matchday และ Player of the Week
- จำกัดการยกเลิก Matchday ให้สตาฟฟ์เท่านั้น
- แบ่งข้อความ check-in ให้ไม่เกิน Discord message limit
- ใช้ atomic claim ป้องกันการประกาศ Player of the Week ซ้ำ
- ตรวจ required columns ของ backup เพิ่มจากการตรวจเพียงชื่อตาราง

ทั้งหมดผ่าน regression tests และ full test suite แล้ว

## ข้อจำกัดที่ยังต้องตรวจภายนอก test suite

- ยังไม่ได้เชื่อมต่อ Discord จริงเพื่อทดสอบ slash command, permission และ persistent interaction แบบ live
- ยังไม่ได้ทดสอบ restore กับฐานข้อมูล production จริง; tests ใช้ temporary database เท่านั้น
- environment ไม่มี `pytest`; การตรวจใช้ `unittest` ซึ่งครอบคลุม test files ปัจจุบัน
- ยังไม่ได้ commit หรือ push GitHub

## การอนุมัติที่ต้องการ

โปรดตรวจไฟล์นี้และเลือกหนึ่งทาง:

- **อนุมัติ commit อย่างเดียว** — สร้าง commit ในเครื่อง แต่ยังไม่ push
- **อนุมัติ commit และ push** — สร้าง commit แล้ว push ไป remote ที่ตั้งค่าไว้
- **ขอแก้ก่อน** — ระบุรายการแก้ไขเพิ่มเติม

จนกว่าจะได้รับการอนุมัติ ฉันจะไม่ commit หรือ push การเปลี่ยนแปลงเหล่านี้
