# อัปเดต: Ticket Tryout · Schedule · Tactic · Result+ · และฟีเจอร์เสริม

## วิธีลง
1. คัดลอกไฟล์ในโฟลเดอร์นี้ไปทับโปรเจกต์เดิม (โครงสร้างโฟลเดอร์เหมือนกัน) — **ไฟล์ .env และ club.db เดิมไม่โดนแตะ**
2. `pip install -r requirements.txt` (เพิ่ม Pillow สำหรับรูปการ์ด/สนาม/สกอร์บอร์ด)
3. ให้บอทมีสิทธิ์ Manage Channels + Manage Roles + Attach Files แล้วรัน `python main.py`
4. ในดิสคอร์ด: `/setup-server` (ดูตัวอย่าง → `confirm:True`), `/setup-tryout`, `/role-panel`, `/setup-check`

## ถ้าโปรเจกต์คุณมี /schedule รุ่นเก่า (ตาราง match_schedules)
ไฟล์ชุดนี้ทับ `cogs/schedule.py` ด้วยรุ่นใหม่ และตอนบอทเปิดครั้งแรกจะ **ย้ายตารางแข่งเก่าเข้าระบบใหม่ให้เอง**
(ผู้กดพร้อม/ไม่ว่าง บอร์ด upcoming-matches ด้วย) · ปุ่มบนการ์ดเก่ายังกดได้ · `/schedule-cancel` ยังใช้ได้ (ใช้เลข #id บนการ์ดใหม่)
ข้อมูลเดิมใน club.db ไม่ถูกลบ
