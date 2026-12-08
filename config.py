"""
ตั้งค่าบอท — แก้ผ่านไฟล์ .env (แนะนำ) หรือแก้ค่าในไฟล์นี้ตรงๆ ก็ได้
"""
import os
from datetime import timedelta, timezone

try:  # python-dotenv เป็นตัวเลือก ถ้าไม่ได้ติดตั้งก็อ่านจาก environment ปกติ
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _int(name: str, default: int = 0) -> int:
    value = os.getenv(name, "").strip()
    try:
        return int(value)
    except ValueError:
        return default


# ───────────────────────── พื้นฐาน ─────────────────────────
TOKEN = os.getenv("DISCORD_TOKEN", "")
GUILD_ID = _int("GUILD_ID")                 # ใส่ไว้จะ sync คำสั่งทันที (ไม่ต้องรอ 1 ชม.)
CLUB_NAME = os.getenv("CLUB_NAME", "").strip()  # ว่าง = ใช้ชื่อเซิร์ฟเวอร์
DB_PATH = os.getenv("DB_PATH", "club.db")
TZ = timezone(timedelta(hours=_int("TZ_OFFSET_HOURS", 7)))  # ไทย = UTC+7

# ───────────────────────── ห้อง ─────────────────────────
# บอทจะหาห้องจาก "ชื่อ" อัตโนมัติ (ตัดอีโมจิ/ขีดคั่นออกก่อน เช่น "📈┃match-results" → "match-results")
# ถ้าอยากระบุตรงๆ ให้ใส่ Channel ID ใน .env
CHANNELS = {
    "tactics":        ("tactics",         _int("CH_TACTICS")),
    "main_team":      ("main-team",       _int("CH_MAIN_TEAM")),
    "match_results":  ("match-results",   _int("CH_MATCH_RESULTS")),
    "scrim_results":  ("mt-scrim-result", _int("CH_SCRIM_RESULTS")),
    "tryouts":        ("tryouts",         _int("CH_TRYOUTS")),
    "tryout_results": ("tryout-results",  _int("CH_TRYOUT_RESULTS")),
    "apps":           ("apps",            _int("CH_APPS")),
    "scrims":         ("scrims",          _int("CH_SCRIMS")),
    "schedule":       ("schedule",        _int("CH_SCHEDULE")),
    "upcoming":       ("upcoming-matches", _int("CH_UPCOMING") or _int("CH_UPCOMING_MATCHES")),
    # ห้องลับของสตาฟฟ์ — เก็บ log (ไม่บังคับ) / private staff log room (optional)
    "staff_log":      ("staff-log",       _int("CH_STAFF_LOG")),
}
OPTIONAL_CHANNELS = {"staff_log", "apps"}      # apps = ของเก่า (ตอนนี้ใช้ห้อง ticket ส่วนตัวแทน) / legacy, tickets replace it

# ───────────────────────── ยศ ─────────────────────────
ROLES = {
    "trialist":   ("Trialists",         _int("ROLE_TRIALIST")),
    "main_team":  ("Main Team Players", _int("ROLE_MAIN_TEAM")),
    "scrim_ping": ("Scrim Ping",        _int("ROLE_SCRIM_PING")),
    "match_ping": ("Match Ping",        _int("ROLE_MATCH_PING")),   # ไม่มี = ใช้ Main Team Players แทน
}
OPTIONAL_ROLES = {"match_ping"}

# ใครมียศที่ "ชื่อมีคำเหล่านี้" (ไม่สนตัวพิมพ์เล็ก/ใหญ่) ถือเป็นสตาฟฟ์ — แอดมินเป็นสตาฟฟ์เสมอ
STAFF_ROLE_KEYWORDS = [
    s.strip().lower()
    for s in os.getenv("STAFF_ROLES", "staff,coach,captain,manager,owner,admin,โค้ช,กัปตัน,สตาฟ").split(",")
    if s.strip()
]

# ───────────────────────── ค่าเริ่มต้นของระบบ ─────────────────────────
SCRIM_REMINDER_MINUTES = _int("SCRIM_REMINDER_MINUTES", 15)
SCHEDULE_REMINDER_MINUTES = _int("SCHEDULE_REMINDER_MINUTES", 30)   # แจ้งเตือนก่อนแข่ง / reminder lead time
# ห้องใบสมัครส่วนตัว (Ticket): หมวดที่ชื่อมีคำนี้ หรือใส่ CATEGORY_TICKETS เป็น ID
TICKET_CATEGORY = os.getenv("TICKET_CATEGORY", "tickets").strip().lower()
TICKET_CATEGORY_ID = _int("CATEGORY_TICKETS")
BACKUP_DIR = os.getenv("BACKUP_DIR", "backups")
BACKUP_KEEP = _int("BACKUP_KEEP", 7)                 # เก็บไฟล์สำรองล่าสุดกี่ไฟล์
DIGEST_WEEKDAY = _int("DIGEST_WEEKDAY", 0)           # สรุปประจำสัปดาห์: 0 = จันทร์
DIGEST_ENABLED = _int("DIGEST_ENABLED", 1) == 1       # โพสต์สรุปประจำสัปดาห์อัตโนมัติ (0 = ปิด)
DIGEST_HOUR = _int("DIGEST_HOUR", 9)                 # ... เวลากี่โมง (ตามโซนเวลาบอท)
CLUB_TEAM_NAME = os.getenv("CLUB_TEAM_NAME", "").strip()   # ชื่อทีมเราในตารางลีก (ว่าง = ชื่อเซิร์ฟเวอร์)
# ภาษาเริ่มต้นของบอท: th หรือ en (ผู้ใช้เปลี่ยนเองได้ด้วย /language หรือเลือก language ในแต่ละคำสั่ง)
DEFAULT_LANG = os.getenv("DEFAULT_LANG", "th").strip().lower()
if DEFAULT_LANG not in ("th", "en"):
    DEFAULT_LANG = "th"

# ไลน์อัพรองรับเฉพาะ 4 / 5 / 7 คน "รวมโกล" (ตัวเลข = จำนวนคนทั้งหมดรวม GK)
LINEUP_SIZES = [4, 5, 7]
LINEUP_FORMATIONS = {
    4: ["2-1", "1-2", "1-1-1"],
    5: ["2-2", "1-2-1", "2-1-1", "1-3", "3-1"],
    7: ["3-2-1", "2-3-1", "3-1-2", "2-2-2", "3-3", "1-3-2", "2-1-2-1"],
}
DEFAULT_FORMATION = {4: "2-1", 5: "2-2", 7: "3-2-1"}
SCRIM_MODES = ["1v1", "2v2", "3v3", "4v4", "5v5", "6v6", "7v7", "8v8", "11v11"]
