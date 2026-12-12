from __future__ import annotations

from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
import config
from utils.guild import is_staff, lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.parsing import TimeParseError, parse_time
from utils.theme import Color, err, make_embed, ok, trunc, ts


def _embed(guild, row, rsvps):
    lang = row["lang"]
    ready = [r for r in rsvps if r["status"] == "ready"]
    no = [r for r in rsvps if r["status"] == "no"]
    e = make_embed(guild, "MATCHDAY HUB", color=Color.MUTED if row["status"] != "scheduled" else Color.GOLD,
                   title=f"⚽ {row['opponent']}",
                   description=tx(lang, "สรุปข้อมูลการแข่งขัน", "Match details and attendance"))
    e.add_field(name=tx(lang, "ประเภท", "Type"), value=row["match_type"], inline=True)
    e.add_field(name=tx(lang, "เวลาแข่ง", "Kickoff"), value=ts(row["start_ts"], "F"), inline=True)
    e.add_field(name=tx(lang, "สถานะ", "Status"), value=row["status"], inline=True)
    e.add_field(name=tx(lang, "โหมด / แผน", "Mode / formation"), value=f"{row['mode'] or '—'} / {row['formation'] or '—'}", inline=True)
    ready_text = "\n".join(f"<@{r['user_id']}>" for r in ready) or "—"
    no_text = "\n".join(f"<@{r['user_id']}>" for r in no) or "—"
    if len(ready_text) > 1000: ready_text = ready_text[:980] + tx(lang, "…และอีกหลายคน", "…and more")
    if len(no_text) > 1000: no_text = no_text[:980] + tx(lang, "…และอีกหลายคน", "…and more")
    e.add_field(name=tx(lang, "พร้อม", "Ready"), value=ready_text, inline=True)
    e.add_field(name=tx(lang, "ไม่ว่าง", "Unavailable"), value=no_text, inline=True)
    if row["note"]:
        e.add_field(name=tx(lang, "รายละเอียด", "Details"), value=row["note"], inline=False)
    e.set_footer(text=f"Matchday #{row['id']}")
    return e


class MatchdayButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mday:(?P<mid>\d+):(?P<act>ready|no|cancel)"):
    def __init__(self, mid: int, act: str, lang="th"):
        labels = {"ready": ("พร้อม", "Ready"), "no": ("ไม่ว่าง", "Unavailable"), "cancel": ("ยกเลิก", "Cancel")}
        emoji = {"ready": "✅", "no": "❌", "cancel": "🔒"}[act]
        style = discord.ButtonStyle.danger if act == "cancel" else discord.ButtonStyle.success if act == "ready" else discord.ButtonStyle.secondary
        super().__init__(discord.ui.Button(label=tx(lang, *labels[act]), emoji=emoji, style=style, custom_id=f"mday:{mid}:{act}"))
        self.mid, self.act = mid, act

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        mid = int(match["mid"])
        cog = interaction.client.get_cog("Matchday")
        row = cog.db.get_matchday(mid) if cog else None
        return cls(mid, match["act"], row["lang"] if row else "th")

    async def callback(self, interaction):
        cog = interaction.client.get_cog("Matchday")
        await cog.handle(interaction, self.mid, self.act)


def _view(row):
    if row["status"] != "scheduled":
        return None
    v = discord.ui.View(timeout=None)
    for act in ("ready", "no", "cancel"):
        v.add_item(MatchdayButton(row["id"], act, row["lang"]))
    return v


class Matchday(commands.Cog):
    def __init__(self, bot): self.bot, self.db = bot, bot.db
    async def cog_load(self): self.bot.add_dynamic_items(MatchdayButton)
    async def cog_unload(self): self.bot.remove_dynamic_items(MatchdayButton)

    @app_commands.command(name="matchday", description=bi("Create a matchday hub", "สร้างโพสต์รวมข้อมูลวันแข่ง"))
    @app_commands.describe(opponent=bi("Opponent team", "ชื่อทีมคู่แข่ง"), match_type=bi("Match type", "ประเภทแมตช์"), time=bi("Date and time", "วันและเวลาแข่ง"), mode=bi("Game mode", "โหมดการแข่งขัน"), formation=bi("Formation (optional)", "แผนการเล่น (ไม่บังคับ)"), note=bi("Details (optional)", "รายละเอียด (ไม่บังคับ)"))
    @lang_option
    @staff_only()
    async def create(self, interaction: discord.Interaction, opponent: str, match_type: str, time: str, mode: str | None = None, formation: str | None = None, note: str | None = None, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        try: start = int(parse_time(time, config.TZ, lang=lang).timestamp())
        except TimeParseError as exc: return await send(interaction, embed=err(str(exc)))
        if start <= int(__import__('time').time()): return await send(interaction, embed=err(tx(lang, "เวลานี้ผ่านไปแล้ว", "That time has passed.")))
        if not opponent.strip() or not match_type.strip(): return await send(interaction, embed=err(tx(lang, "กรอกชื่อทีมและประเภทแมตช์", "Opponent and match type are required.")))
        mid = self.db.create_matchday(interaction.guild_id, interaction.channel_id, trunc(opponent.strip(), 60), trunc(match_type.strip(), 40), start, trunc(mode, 30) if mode else None, trunc(formation, 30) if formation else None, trunc(note, 300) if note else None, interaction.user.id, lang)
        row = self.db.get_matchday(mid)
        msg = await interaction.channel.send(embed=_embed(interaction.guild, row, []), view=_view(row))
        self.db.set_matchday_message(mid, msg.channel.id, msg.id)
        await send(interaction, embed=ok(tx(lang, f"สร้าง Matchday Hub #{mid} แล้ว", f"Created Matchday Hub #{mid}.")))

    @app_commands.command(name="matchday-edit", description=bi("Edit a scheduled matchday hub", "แก้ไข Matchday Hub ที่กำลังรอแข่ง"))
    @app_commands.describe(matchday_id=bi("Matchday ID", "หมายเลข Matchday"), opponent=bi("New opponent (optional)", "คู่แข่งใหม่ (ไม่บังคับ)"), match_type=bi("New match type (optional)", "ประเภทแมตช์ใหม่ (ไม่บังคับ)"), time=bi("New date and time (optional)", "วันเวลาใหม่ (ไม่บังคับ)"), mode=bi("New game mode (optional)", "โหมดใหม่ (ไม่บังคับ)"), formation=bi("New formation (optional)", "แผนใหม่ (ไม่บังคับ)"), note=bi("New details (optional)", "รายละเอียดใหม่ (ไม่บังคับ)"))
    @lang_option
    @staff_only()
    async def edit(self, interaction: discord.Interaction, matchday_id: app_commands.Range[int, 1], opponent: str | None = None, match_type: str | None = None, time: str | None = None, mode: str | None = None, formation: str | None = None, note: str | None = None, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        row = self.db.get_matchday(matchday_id)
        if not row or row["guild_id"] != interaction.guild_id:
            return await send(interaction, embed=err(tx(lang, "ไม่พบ Matchday นี้", "Matchday not found.")))
        if row["status"] != "scheduled":
            return await send(interaction, embed=err(tx(lang, "แก้ไขได้เฉพาะแมตช์ที่ยังไม่ปิด", "Only scheduled matchdays can be edited.")))
        if all(value is None for value in (opponent, match_type, time, mode, formation, note)):
            return await send(interaction, embed=err(tx(lang, "ระบุข้อมูลใหม่อย่างน้อยหนึ่งช่อง", "Provide at least one field to update.")))
        updates = {}
        if opponent is not None: updates["opponent"] = trunc(opponent.strip(), 60)
        if match_type is not None: updates["match_type"] = trunc(match_type.strip(), 40)
        if time is not None:
            try: updates["start_ts"] = int(parse_time(time, config.TZ, lang=lang).timestamp())
            except TimeParseError as exc: return await send(interaction, embed=err(str(exc)))
            if updates["start_ts"] <= int(__import__("time").time()):
                return await send(interaction, embed=err(tx(lang, "เวลานี้ผ่านไปแล้ว", "That time has passed.")))
        if mode is not None: updates["mode"] = trunc(mode, 30) if mode else ""
        if formation is not None: updates["formation"] = trunc(formation, 30) if formation else ""
        if note is not None: updates["note"] = trunc(note, 300) if note else ""
        try: self.db.update_matchday(matchday_id, **updates)
        except ValueError as exc: return await send(interaction, embed=err(tx(lang, "ข้อมูลไม่ถูกต้อง", "Invalid update.") + f" ({exc})"))
        await self._refresh(interaction.guild, matchday_id)
        await send(interaction, embed=ok(tx(lang, f"แก้ไข Matchday #{matchday_id} แล้ว", f"Updated Matchday #{matchday_id}.")))

    @app_commands.command(name="matchday-cancel", description=bi("Cancel a matchday hub", "ยกเลิก Matchday Hub"))
    @app_commands.describe(matchday_id=bi("Matchday ID", "หมายเลข Matchday"))
    @lang_option
    @staff_only()
    async def cancel(self, interaction: discord.Interaction, matchday_id: app_commands.Range[int, 1], language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        row = self.db.get_matchday(matchday_id)
        if not row or row["guild_id"] != interaction.guild_id: return await send(interaction, embed=err(tx(lang, "ไม่พบ Matchday นี้", "Matchday not found.")))
        self.db.set_matchday_status(matchday_id, "cancelled")
        await self._refresh(interaction.guild, matchday_id)
        await send(interaction, embed=ok(tx(lang, "ยกเลิกแล้ว", "Cancelled.")))

    async def _refresh(self, guild, mid):
        row = self.db.get_matchday(mid)
        channel = guild.get_channel(row["channel_id"]) if row and row["channel_id"] else None
        if channel and row["message_id"]:
            await channel.get_partial_message(row["message_id"]).edit(embed=_embed(guild, row, self.db.get_matchday_rsvps(mid)), view=_view(row))

    async def handle(self, interaction, mid, act):
        row = self.db.get_matchday(mid)
        lang = row["lang"] if row else resolve(self.db, interaction)
        if not row or row["guild_id"] != interaction.guild_id: return await send(interaction, embed=err(tx(lang, "ไม่พบ Matchday นี้", "Matchday not found.")))
        if act == "cancel":
            if not is_staff(interaction.user): return await send(interaction, embed=err(tx(lang, "เฉพาะสตาฟฟ์เท่านั้น", "Only staff can cancel a Matchday.")))
            self.db.set_matchday_status(mid, "cancelled")
        elif row["status"] != "scheduled": return await send(interaction, embed=err(tx(lang, "ปิดรายการแล้ว", "This matchday is closed.")))
        else: self.db.set_matchday_rsvp(mid, interaction.user.id, interaction.user.display_name, act)
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        await self._refresh(interaction.guild, mid)
        message = tx(row["lang"], "บันทึกการตอบรับแล้ว", "Your response was recorded.") if act != "cancel" else tx(row["lang"], "ยกเลิก Matchday แล้ว", "Matchday cancelled.")
        await send(interaction, content=message)

async def setup(bot): await bot.add_cog(Matchday(bot))
