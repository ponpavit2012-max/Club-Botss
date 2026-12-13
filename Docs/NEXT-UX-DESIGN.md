# Next UX and Analytics Design — IMA TH BOT

วันที่: 2026-12-12
สถานะ: รอเจ้าของโปรเจกต์อนุมัติก่อนเริ่มแก้โค้ด

## Intent

ปรับประสบการณ์ใช้งานคำสั่งฟีเจอร์ใหม่ให้ดูเป็นระบบเดียวกัน ใช้งานผ่านปุ่ม/dropdown มากขึ้น รองรับข้อมูล legacy ก่อนฟีเจอร์ใหม่ และทำ Availability เป็นบอร์ดรายวันที่ไม่สร้างโพสต์ซ้ำในห้อง

## Scope ที่เลือก

- ใช้แนวทาง **แก้เฉพาะจุด** ไม่สร้าง Club Hub หรือ dashboard รวมใหม่ในรอบนี้
- ใช้ Availability แบบ **ข้อความเดียวอัปเดตทุกวัน** และบันทึก `guild_id/channel_id/message_id` เพื่ออัปเดตหลัง restart
- รายงาน legacy แบบ **ครอบคลุมทุกข้อมูลที่มีอยู่** โดยอ่านข้อมูลเดิมแบบ read-only
- ยังไม่เปลี่ยนชื่อหรือพฤติกรรมคำสั่งเดิม

## Goals

### 1. Unified embeds

สร้าง helper สำหรับ embed รุ่นใหม่ให้มีรูปแบบเดียวกัน:

- header/สีตามธีมกลาง
- title, summary, status fields และ footer ที่สม่ำเสมอ
- แสดงจำนวนข้อมูลและช่วงเวลา
- แบ่งหน้าเมื่อเกิน Discord limits
- ไทย/English ตามภาษาที่เลือกหรือภาษาที่บันทึกกับโพสต์

### 2. Daily Availability Board

ใช้ข้อความเดียวต่อ guild ต่อห้องที่กำหนด:

```text
📅 Roster Availability — 12 Dec 2026

✅ Ready       8 players
🛌 Resting     2 players
🚫 Away        1 player
⏳ No response  5 players

[✅ Ready] [🛌 Resting] [🚫 Away]
[ดูรายชื่อ] [รีเฟรชบอร์ด]
```

- ผู้เล่นกดปุ่มเพื่อตั้งสถานะของตนเอง ไม่ต้องพิมพ์คำสั่งซ้ำ
- ปุ่มอ้างอิง guild/message state และทำงานหลัง restart
- board อัปเดตเมื่อกดปุ่ม และ refresh เมื่อขึ้นวันใหม่
- สถานะหมดอายุตาม `config.TZ`
- สมาชิกเห็นสรุปที่จำเป็น; รายละเอียด note แสดงเฉพาะผู้มีสิทธิ์ตามนโยบายปัจจุบัน
- staff มีคำสั่งสร้าง/ย้าย/refresh board หากข้อความหาย
- ไม่สร้างโพสต์ใหม่ทุกวัน และไม่ลบข้อมูล availability เดิม

### 3. Player of the Week usability

เลิกพึ่งการ parse ข้อความ `@ชื่อ @ชื่อ` เป็นหลัก:

- ใช้ `discord.ui.UserSelect` หรือ select modal สำหรับเลือกผู้เข้าชิง 2–4 คน
- จำกัดผู้เลือกให้อยู่ใน guild และไม่ใช่ bot
- เก็บผู้เข้าชิงลง database เหมือนเดิม
- คงเส้นทางข้อความเดิมไว้เป็น fallback โดยรองรับทั้ง `<@id>`, `<@!id>` และชื่อที่ resolve ได้เมื่อไม่กำกวม
- แสดง preview ผู้เข้าชิงก่อนสร้าง poll
- ปุ่ม vote/close ยังคง persistent และใช้ภาษาของโพสต์

### 4. Dropdown assistance

เพิ่มเฉพาะจุดที่ลดการพิมพ์และไม่เกินข้อจำกัด Discord:

- Player Week: UserSelect สำหรับ nominees
- Matchday/Check-in: select สำหรับเลือก Matchday ที่อยู่ใน guild และยังเปิดอยู่
- Match Notes: select สำหรับ match reference จากรายการที่ผู้ใช้มีสิทธิ์เห็น เมื่อจำนวนรายการไม่เกิน Discord limit; ถ้ามากให้ใช้ ID/text fallback
- Availability: ปุ่ม status ไม่ใช้ dropdown เพราะมีเพียงสามสถานะและกดเร็วกว่า

### 5. Legacy analysis

เพิ่มรายงานแยกใหม่แบบ read-only เช่น `/club-insights` หรือขยาย helper รายงาน โดยรวม:

- roster ปัจจุบันเป็น denominator/member context
- trainings + training_rsvp: present/unavailable/unsure/no response
- fixtures เดิม: จำนวนแมตช์ตามช่วงเวลา/ประเภท/สถานะ
- matches เดิม: ชนะ/เสมอ/แพ้, ประตูได้/เสีย และฟอร์ม
- match_events: goals/assists ตามข้อมูลที่มี
- polls เดิม: จำนวนรอบและผลโหวตเท่าที่ schema เดิมรองรับ

ทุก report ต้องระบุ:

- ช่วงวันที่และ timezone
- ตาราง/แหล่งข้อมูลที่ใช้
- ข้อมูลที่ไม่มีในช่วงนั้น
- ไม่ตีความ no response เป็น absence
- ไม่เขียนหรือ migrate ข้อมูล legacy เพื่อทำรายงาน

## Non-goals

- ไม่รวมคำสั่งทั้งหมดเข้า command group ใหม่
- ไม่เปลี่ยน `/schedule`, `/training`, `/result`, `/motm-vote` เดิม
- ไม่ส่งข้อมูลไปบริการภายนอก
- ไม่สร้างโพสต์ Availability ใหม่ทุกวัน
- ไม่จัดอันดับหรือตัดสินผู้เล่นอัตโนมัติจากข้อมูล legacy

## Approaches considered

### A. แก้เฉพาะจุด — เลือก
เพิ่ม helper, board state และ UI controls ใน cog ที่เกี่ยวข้อง ใช้ schema ใหม่แบบ additive และอ่าน legacy แบบ read-only เหมาะกับข้อจำกัด backward compatibility และลดความเสี่ยงต่อคำสั่งเดิม

### B. Club Hub รวมทุกหมวด
ประสบการณ์เชื่อมโยงที่สุด แต่ต้องเปลี่ยน navigation และเพิ่ม state ของศูนย์กลางจำนวนมาก จึงเกินขอบเขตรอบนี้

### C. หลาย dashboard แยกห้อง
หาโพสต์ง่ายแต่ดูแลหลายข้อความ/สิทธิ์ และเสี่ยงโพสต์ซ้ำ จึงไม่เลือก

## Data/schema proposal

เพิ่มหรือใช้ตารางใหม่แบบ additive:

- `board_messages` หรือ record ใหม่สำหรับ `availability_daily` ต่อ guild/channel
- คอลัมน์/ตาราง state เท่าที่จำเป็นสำหรับ date key และ language
- ใช้ `player_availability` เดิมสำหรับสถานะรายคน
- ไม่แก้ข้อมูล legacy เดิม

## Acceptance criteria

- Embed ใหม่ใช้ helper ธีมกลางและไม่เกิน Discord limits
- Availability board มีข้อความเดียวต่อ guild/channel, อัปเดตได้หลัง restart และเปลี่ยนวันตาม `config.TZ`
- กด status button แล้วบันทึก/อัปเดต board ได้โดยไม่ต้องพิมพ์ command
- Player Week เลือกผู้เข้าชิงด้วย UserSelect ได้ และยังมี fallback ที่รองรับ mention formats
- Dropdown ที่เพิ่มตรวจ guild scope และสิทธิ์ทุกครั้ง
- Legacy report อ่านข้อมูลเก่าได้โดยไม่เปลี่ยน row หรือ schema เดิม
- ทุก command/output/control รองรับไทย/English
- เพิ่ม tests สำหรับ restart, timezone boundary, missing legacy rows, permissions, duplicate clicks, Discord limits และ mention parsing
- รัน full test suite และ compile ก่อนส่ง review

## คำถามที่ยังต้องยืนยัน

ไม่มีคำถามด้าน product เพิ่มจากตัวเลือกที่เลือกแล้ว; รายละเอียดชื่อ command, ห้อง board และจำนวนรายการ select ให้ผู้พัฒนาตัดสินตาม config/ข้อจำกัด Discord โดยคง backward compatibility
