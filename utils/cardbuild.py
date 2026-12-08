"""
🪪 สร้างการ์ดนักเตะจากสถิติจริงของสโมสร — ใช้ร่วมกันใน /card, ประกาศผ่านคัดตัว, ผู้ชนะโหวต
Builds the player card from real club stats (used by /card, tryout-pass, MOTM vote winner).

เรตติ้งคำนวณจากสถิติที่บอทเก็บเท่านั้น (ประตู แอสซิสต์ MOTM ความน่าเชื่อถือ ฟอร์ม จำนวนนัด) — ไม่ใช่ค่าพลังจากเกม
Ratings come only from stats the bot records, not from in-game attributes.
"""
from __future__ import annotations

import io
import time

import discord

from utils import images
from utils.theme import club_name

LABELS = ("GOL", "AST", "MVP", "REL", "FRM", "APP")


def compute(db, guild_id: int, user_id: int) -> tuple[int, list[tuple[str, int]], dict]:
    s = db.player_stats(guild_id, user_id)
    att = db.player_attendance(guild_id, user_id, int(time.time()))
    form = db.recent_form(guild_id, 5).get(user_id, 0)
    rel = 60 if att["rate"] is None else 40 + att["rate"] * 59
    vals = [40 + s["goals"] * 6, 40 + s["assists"] * 7, 40 + s["motm"] * 12, rel, 40 + form * 5,
            40 + s["involved"] * 5]
    vals = [int(max(40, min(99, v))) for v in vals]
    weights = (0.30, 0.20, 0.15, 0.15, 0.10, 0.10)
    ovr = int(round(sum(v * w for v, w in zip(vals, weights))))
    return ovr, list(zip(LABELS, vals)), {"stats": s, "attendance": att, "form": form}


async def _avatar(member: discord.abc.User) -> bytes | None:
    try:
        return await member.display_avatar.replace(size=256, format="png").read()
    except Exception:
        return None


async def build_card_bytes(db, guild: discord.Guild, member: discord.Member) -> tuple[bytes | None, int]:
    ovr, stats, _ = compute(db, guild.id, member.id)
    roster = db.get_roster_member(guild.id, member.id)
    position = (roster["position"] or "").split("/")[0].strip()[:4] if roster else ""
    data = images.player_card_image(
        name=(roster["ign"] if roster and roster["ign"] else member.display_name),
        number=roster["number"] if roster else None,
        position=position, ovr=ovr, stats=stats, club=club_name(guild), avatar=await _avatar(member))
    return data, ovr


async def build_card_file(db, guild: discord.Guild, member: discord.Member, lang: str = "th") -> discord.File | None:
    data, _ = await build_card_bytes(db, guild, member)
    return discord.File(io.BytesIO(data), filename="card.png") if data else None
