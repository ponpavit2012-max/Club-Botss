"""
📅 ระบบตารางแข่ง & แจ้งเตือนอัตโนมัติ — /schedule /noshow /attendance  (Match schedule, Thai / English)

/schedule → การ์ดลงห้อง schedule + บอร์ด "แมตช์ถัดไป" ในห้อง upcoming-matches (อัปเดตให้เอง)
ปุ่ม ⚽ พร้อมลงสนาม / ❌ ไม่ว่าง เช็กตัวจริง · 📋 สร้างไลน์อัพจากคนที่กดพร้อม · แจ้งเตือนก่อนแข่งแท็ก @Match Ping
บันทึกผลด้วย /result ชื่อคู่แข่งเดียวกัน → บอทปิดแมตช์นี้ให้เอง
"""
from __future__ import annotations

import logging
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
from utils.guild import (can_send, find_channel, find_role, guild_lang, is_staff, lang_option, ping_role, send,
                         staff_only)
from utils.i18n import bi, norm, resolve, tx
from utils.parsing import FormationError, TimeParseError, parse_formation, parse_time
from utils.tactics import Player, assign_players, attendance_text, group_of
from utils.theme import MEDALS, Color, bar, club_name, err, make_embed, ok, trunc, ts

log = logging.getLogger("clubbot.schedule")

TYPES = {  # key: (icon, ไทย, English, สี)
    "league":   ("🏆", "แมตช์ลีก", "League Match", Color.GOLD),
    "cup":      ("🏅", "ทัวร์นาเมนต์", "Tournament", Color.GOLD),
    "friendly": ("🤝", "กระชับมิตร", "Friendly", Color.GOLD),
    "scrim":    ("🎮", "สกริม", "Scrim", Color.GOLD),
}
TYPE_CHOICES = [app_commands.Choice(name=f"{i} {en} · {th}", value=k) for k, (i, th, en, _) in TYPES.items()]
STATUS = {
    "scheduled": ("🟢 **กำหนดการแข่ง**", "🟢 **Scheduled**"),
    "done":      ("✅ **แข่งจบแล้ว**", "✅ **Finished**"),
    "cancelled": ("⚫ **ยกเลิก**", "⚫ **Cancelled**"),
}


def _lang(fx) -> str:
    return norm(fx["lang"])


def _size(mode: str | None) -> int:
    try:
        return int((mode or "").lower().split("v")[0])
    except ValueError:
        return 5


def type_label(key: str, lang: str) -> tuple[str, str]:
    icon, th, en, _ = TYPES.get(key, TYPES["scrim"])
    return icon, tx(lang, th, en)


# ═════════════════════ หน้าตา / Look ═════════════════════
def build_embed(guild, fx, rsvps) -> discord.Embed:
    """การ์ดตารางแข่งแบบเดิม — ไม่จำกัดจำนวนคน / the original open RSVP card (no player cap)"""
    lang = _lang(fx)
    icon, label = type_label(fx["match_type"], lang)
    color = TYPES.get(fx["match_type"], TYPES["scrim"])[3] if fx["status"] == "scheduled" else Color.MUTED
    if fx["status"] == "scheduled":
        desc = tx(lang, "เตรียมพร้อมสำหรับวันแข่ง! รายละเอียดด้านล่าง", "Get ready for match day! Match details are below.")
    else:
        th_s, en_s = STATUS[fx["status"]]
        desc = tx(lang, th_s, en_s)
    embed = make_embed(guild, "MATCH SCHEDULE", color=color, title=f"⚽  {fx['opponent']}", description=desc)

    mode_txt = "—"
    if fx["mode"]:
        mode_txt = fx["mode"] + (" Include GK" if _size(fx["mode"]) >= 3 else "")
    if fx["formation"]:
        mode_txt += f"\n`{fx['formation']}`"
    embed.add_field(name=tx(lang, "🏷️  ประเภทแมตช์", "🏷️  Match type"), value=f"{icon} {label}", inline=True)
    embed.add_field(name=tx(lang, "🕒  วัน & เวลา", "🕒  Date & time"),
                    value=f"{ts(fx['start_ts'], 'F')}\n{ts(fx['start_ts'], 'R')}", inline=True)
    embed.add_field(name=tx(lang, "🧠  โหมด / แผนการเล่น", "🧠  Mode / game plan"), value=mode_txt, inline=True)
    if fx["note"]:
        embed.add_field(name=tx(lang, "📝  รายละเอียด", "📝  Details"), value=fx["note"], inline=False)

    ready = [r for r in rsvps if r["status"] == "ready"]
    no = [r for r in rsvps if r["status"] == "no"]
    ready_txt = "\n".join(f"<@{r['user_id']}>" + (" 🚫" if r["noshow"] else "") for r in ready[:30]) or "—"
    no_txt = "\n".join(f"<@{r['user_id']}>" for r in no[:30]) or "—"
    embed.add_field(name=f"⚽  {tx(lang, 'พร้อมลงสนาม', 'Ready')} ({len(ready)})", value=ready_txt, inline=True)
    embed.add_field(name=f"❌  {tx(lang, 'ไม่ว่าง', 'Unavailable')} ({len(no)})", value=no_txt, inline=True)
    embed.add_field(name=tx(lang, "📊  สถานะการตอบ", "📊  RSVP status"),
                    value=tx(lang, f"ตอบแล้ว {len(rsvps)} คน", f"{len(rsvps)} responses"), inline=True)
    embed.set_footer(text=f"Match #{fx['id']}  •  " + (
        tx(lang, "กดปุ่มเพื่ออัปเดต RSVP ของคุณ", "Use the buttons to update your RSVP")
        if fx["status"] == "scheduled" else tx(lang, "ปิดแล้ว", "Closed")))
    return embed


def build_view(fx) -> discord.ui.View | None:
    if fx["status"] != "scheduled":
        return None
    lang, fid = _lang(fx), fx["id"]
    view = discord.ui.View(timeout=None)
    view.add_item(FixtureButton(fid, "ready", tx(lang, "พร้อมลงสนาม", "Ready to play"), "⚽", discord.ButtonStyle.success))
    view.add_item(FixtureButton(fid, "no", tx(lang, "ไม่ว่าง", "Can't make it"), "❌", discord.ButtonStyle.danger))
    view.add_item(FixtureButton(fid, "lineup", tx(lang, "สร้างไลน์อัพ", "Build lineup"), "📋", discord.ButtonStyle.primary))
    view.add_item(FixtureButton(fid, "cancel", tx(lang, "ยกเลิก", "Cancel"), "🗑️", discord.ButtonStyle.secondary))
    return view


class FixtureButton(discord.ui.DynamicItem[discord.ui.Button],
                    template=r"fx:(?P<fid>\d+):(?P<act>ready|no|lineup|cancel)"):
    def __init__(self, fid: int, act: str, label: str | None = None, emoji: str | None = None,
                 style: discord.ButtonStyle = discord.ButtonStyle.secondary):
        super().__init__(discord.ui.Button(label=label, emoji=emoji, style=style, custom_id=f"fx:{fid}:{act}"))
        self.fid, self.act = fid, act

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(int(match["fid"]), match["act"])

    async def callback(self, interaction: discord.Interaction):
        cog: Schedule = interaction.client.get_cog("Schedule")
        await cog.handle_button(interaction, self.fid, self.act)


class LegacyScheduleButton(discord.ui.DynamicItem[discord.ui.Button],
                           template=r"matchschedule:(?P<sid>\d+):(?P<act>ready|unavailable)"):
    """ปุ่มบนการ์ด /schedule รุ่นเก่า — แปลงเป็นแมตช์ใหม่ตาม message id แล้วใช้งานต่อได้"""

    def __init__(self, sid: int, act: str):
        super().__init__(discord.ui.Button(label="…", custom_id=f"matchschedule:{sid}:{act}"))
        self.act = act

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(int(match["sid"]), match["act"])

    async def callback(self, interaction: discord.Interaction):
        cog: Schedule = interaction.client.get_cog("Schedule")
        row = cog.db._one("SELECT id FROM fixtures WHERE guild_id = ? AND message_id = ?",
                          (interaction.guild_id, interaction.message.id))
        if not row:
            return await send(interaction, embed=err(tx(resolve(cog.db, interaction), "ไม่พบแมตช์นี้แล้ว",
                                                         "This match no longer exists.")))
        await cog.handle_button(interaction, row["id"], "ready" if self.act == "ready" else "no")


# ═════════════════════ COG ═════════════════════
class Schedule(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.bot.add_dynamic_items(FixtureButton, LegacyScheduleButton)
        self.scheduler.start()

    async def cog_unload(self):
        self.bot.remove_dynamic_items(FixtureButton, LegacyScheduleButton)
        self.scheduler.cancel()

    # ═════════════ /schedule ═════════════
    @app_commands.command(
        name="schedule",
        description=bi("Add a match to the schedule (card + ready check + reminder)",
                       "สร้างตารางแข่ง (การ์ด + เช็กชื่อลงสนาม + แจ้งเตือน)"))
    @app_commands.describe(
        match_type=bi("League Match or Scrim", "ประเภทแมตช์: ลีก หรือ สกริม"),
        opponent=bi("Opponent team name", "ชื่อทีมคู่แข่ง"),
        time=bi("Date & time, e.g. 21:00, tomorrow 20:30, 25/12 21:00", "วัน-เวลา เช่น 21:00, พรุ่งนี้ 20:30, 25/12 21:00"),
        mode=bi("Mode, e.g. 5v5 (players per side incl. GK)", "โหมด เช่น 5v5"),
        formation=bi("Formation, e.g. 2-2 (optional)", "แผนการเล่น เช่น 2-2 (ไม่บังคับ)"),
        note=bi("Details: server, rules, lobby (optional)", "รายละเอียด เช่น เซิร์ฟเวอร์ กติกา (ไม่บังคับ)"),
        ping=bi("Ping the match role now?", "แท็กยศแจ้งตอนสร้างเลยไหม"))
    @app_commands.choices(match_type=TYPE_CHOICES,
                          mode=[app_commands.Choice(name=m, value=m) for m in config.SCRIM_MODES])
    @lang_option
    @staff_only()
    async def schedule(self, interaction: discord.Interaction, match_type: app_commands.Choice[str],
                       opponent: str, time: str, mode: app_commands.Choice[str],
                       formation: str | None = None, note: str | None = None, ping: bool = False,
                       language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        try:
            start = parse_time(time, config.TZ, lang=lang)
            size = _size(mode.value)
            if formation:
                formation, _ = parse_formation(formation, size if size in config.LINEUP_SIZES else None, lang)
        except (TimeParseError, FormationError) as e:
            return await send(interaction, embed=err(str(e)))
        if start.timestamp() < _now():
            return await send(interaction, embed=err(tx(lang, "เวลานี้ผ่านไปแล้ว", "That time has already passed.")))

        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        channel = find_channel(guild, "schedule")
        if not can_send(channel, guild.me):
            channel = interaction.channel
        fid = self.db.add_fixture(guild.id, channel.id, match_type.value, trunc(opponent.strip(), 60),
                                  int(start.timestamp()), mode.value, formation, trunc(note, 300) if note else None,
                                  interaction.user.id, lang)
        fx = self.db.get_fixture(fid)
        role = ping_role(guild) if ping else None
        icon, label = type_label(fx["match_type"], lang)
        msg = await channel.send(
            content=(f"{role.mention} " if role else "") + tx(
                lang, f"{icon} **{label}** vs **{fx['opponent']}** — กดยืนยันความพร้อมด้านล่าง!",
                f"{icon} **{label}** vs **{fx['opponent']}** — confirm your availability below!"),
            embed=build_embed(guild, fx, []), view=build_view(fx),
            allowed_mentions=discord.AllowedMentions(roles=True))
        self.db.set_fixture_message(fid, channel.id, msg.id)
        await self.refresh_board(guild)
        await send(interaction, embed=ok(tx(lang, f"เพิ่มตารางแข่ง **#{fid}** แล้ว → {msg.jump_url}",
                                            f"Added fixture **#{fid}** → {msg.jump_url}")))

    @schedule.autocomplete("formation")
    async def _formation_ac(self, interaction: discord.Interaction, current: str):
        try:
            size = _size(getattr(getattr(interaction.namespace, "mode", None), "value", None)
                         or str(getattr(interaction.namespace, "mode", "")))
        except Exception:
            size = None
        sizes = [size] if size in config.LINEUP_FORMATIONS else list(config.LINEUP_FORMATIONS)
        return [app_commands.Choice(name=f"⚽ {f}  ({n})", value=f)
                for n in sizes for f in config.LINEUP_FORMATIONS[n] if current.strip() in f][:25]

    # ═════════════ ปุ่ม / Buttons ═════════════
    @app_commands.command(name="schedule-cancel", description=bi("Cancel a scheduled match", "ยกเลิกตารางแข่งขัน"))
    @app_commands.describe(match_id=bi("Schedule ID shown on the card (#id)", "หมายเลขแมตช์บนการ์ดตารางแข่ง"))
    @lang_option
    @staff_only()
    async def schedule_cancel(self, interaction: discord.Interaction, match_id: app_commands.Range[int, 1],
                              language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        fx = self.db.get_fixture(match_id)
        if not fx or fx["guild_id"] != interaction.guild_id or fx["status"] != "scheduled":
            return await send(interaction, embed=err(tx(lang, "ไม่พบตารางแข่งที่ยังเปิดอยู่ด้วย ID นี้",
                                                        "No active schedule found with that ID.")))
        self.db.set_fixture_status(match_id, "cancelled")
        await self._edit_card(self.db.get_fixture(match_id))
        await self.refresh_board(interaction.guild)
        await send(interaction, embed=ok(tx(lang, f"ยกเลิกตารางแข่ง #{match_id} แล้ว", f"Cancelled schedule #{match_id}.")))

    async def handle_button(self, interaction: discord.Interaction, fid: int, act: str):
        fx = self.db.get_fixture(fid)
        lang = resolve(self.db, interaction)
        if not fx or fx["status"] != "scheduled":
            return await send(interaction, embed=err(tx(lang, "แมตช์นี้ปิดไปแล้ว", "This fixture is closed.")))
        lang = _lang(fx)
        user = interaction.user

        if act in ("ready", "no"):
            self.db.set_fixture_rsvp(fid, user.id, user.display_name, act)
            return await self.refresh_card(interaction, fid)
        if not is_staff(user) and user.id != fx["created_by"]:
            return await send(interaction, embed=err(tx(lang, "เฉพาะสตาฟฟ์หรือคนสร้างตารางเท่านั้น",
                                                        "Only staff or the fixture's creator can do that.")))
        if act == "cancel":
            self.db.set_fixture_status(fid, "cancelled")
            await self.refresh_card(interaction, fid)
            return await self.refresh_board(interaction.guild)
        if act == "lineup":
            return await self.build_lineup(interaction, fx)

    async def refresh_card(self, interaction: discord.Interaction, fid: int):
        fx = self.db.get_fixture(fid)
        await interaction.response.edit_message(embed=build_embed(interaction.guild, fx, self.db.fixture_rsvps(fid)),
                                                view=build_view(fx))

    async def build_lineup(self, interaction: discord.Interaction, fx):
        """สร้างไลน์อัพจากคนที่กดพร้อม จัดตำแหน่งตามที่ถนัดในทำเนียบ / lineup from the players who pressed Ready"""
        from cogs.lineup import build_embed as lineup_embed, build_view as lineup_view
        lang = _lang(fx)
        size = _size(fx["mode"])
        if size not in config.LINEUP_SIZES:
            return await send(interaction, embed=err(tx(
                lang, f"ไลน์อัพรองรับเฉพาะโหมด {', '.join(f'{n}v{n}' for n in config.LINEUP_SIZES)}",
                f"Lineups only support {', '.join(f'{n}v{n}' for n in config.LINEUP_SIZES)}.")))
        ready = [r for r in self.db.fixture_rsvps(fx["id"]) if r["status"] == "ready"]
        if not ready:
            return await send(interaction, embed=err(tx(lang, "ยังไม่มีใครกดพร้อมลงสนาม", "Nobody has pressed Ready yet.")))
        try:
            formation, slots = parse_formation(fx["formation"] or config.DEFAULT_FORMATION[size], size, lang)
        except FormationError as e:
            return await send(interaction, embed=err(str(e)))

        form = self.db.recent_form(interaction.guild_id)
        att = {a["user_id"]: a for a in self.db.attendance(interaction.guild_id, _now())}
        cands = []
        for r in ready:
            roster = self.db.get_roster_member(interaction.guild_id, r["user_id"])
            a = att.get(r["user_id"])
            rate = ((a["ready"] - (a["noshow"] or 0)) / a["ready"]) if a else 0.7
            cands.append(Player(r["user_id"], r["user_name"] or str(r["user_id"]),
                                group_of(roster["position"]) if roster else None,
                                form.get(r["user_id"], 0) + rate * 5))
        assigned = assign_players(slots, cands)

        guild, channel = interaction.guild, interaction.channel
        lid = self.db.create_lineup(guild.id, channel.id, formation, f"vs {fx['opponent']}", interaction.user.id,
                                    fx["start_ts"], slots, lang)
        placed = set()
        for idx, p in assigned.items():
            self.db.lineup_set_slot(lid, idx, p.user_id, p.name)
            placed.add(p.user_id)
        for r in ready:
            if r["user_id"] not in placed:
                self.db.lineup_add_bench(lid, r["user_id"], r["user_name"] or "")
        lineup = self.db.get_lineup(lid)
        slots_db, bench = self.db.get_slots(lid), self.db.get_bench(lid)
        await interaction.response.defer(ephemeral=True)
        msg = await channel.send(embed=lineup_embed(guild, lineup, slots_db, bench), view=lineup_view(lineup, slots_db))
        self.db.set_lineup_message(lid, msg.id)
        await send(interaction, embed=ok(tx(
            lang, f"สร้างไลน์อัพจากคนที่กดพร้อม {len(placed)} คนแล้ว (สำรอง {len(bench)}) → {msg.jump_url}",
            f"Built a lineup from the Ready players: {len(placed)} placed, {len(bench)} on the bench → {msg.jump_url}")))

    # ═════════════ บอร์ดแมตช์ถัดไป / Upcoming board ═════════════
    async def refresh_board(self, guild: discord.Guild) -> None:
        channel = find_channel(guild, "upcoming")
        if not can_send(channel, guild.me):
            return
        lang = "en"   # บอร์ดสาธารณะใช้ภาษาอังกฤษเสมอ / the public board is always English
        fixtures = self.db.upcoming_fixtures(guild.id, _now(), limit=6)
        embed = make_embed(guild, "UPCOMING MATCHES", color=Color.GOLD, title="⏳  Upcoming matches")
        if not fixtures:
            embed.description = "No matches scheduled yet — staff can add one with `/schedule`"
        else:
            nxt = fixtures[0]
            icon, label = type_label(nxt["match_type"], lang)
            ready = sum(1 for r in self.db.fixture_rsvps(nxt["id"]) if r["status"] == "ready")
            link = f"https://discord.com/channels/{nxt['guild_id']}/{nxt['channel_id']}/{nxt['message_id']}"
            embed.description = (
                f"**NEXT**\n# {icon} vs {nxt['opponent']}\n"
                f"🕘 {ts(nxt['start_ts'], 'F')}  ·  {ts(nxt['start_ts'], 'R')}\n"
                f"> {label}" + (f" · {nxt['mode']}" if nxt["mode"] else "") +
                f" · ⚽ {ready} ready · [RSVP]({link})")
            rest = []
            for fx in fixtures[1:]:
                i, _ = type_label(fx["match_type"], lang)
                rest.append(f"{i} **{trunc(fx['opponent'], 22)}** — {ts(fx['start_ts'], 'f')} ({ts(fx['start_ts'], 'R')})"
                            f"  [↗](https://discord.com/channels/{fx['guild_id']}/{fx['channel_id']}/{fx['message_id']})")
            if rest:
                embed.add_field(name="📅  After that", value="\n".join(rest), inline=False)
        embed.set_footer(text="Updated automatically from /schedule")

        board = self.db.get_board(guild.id, "upcoming")
        if board and board["channel_id"] == channel.id:
            try:
                await channel.get_partial_message(board["message_id"]).edit(embed=embed)
                return
            except discord.HTTPException:
                pass
        try:
            msg = await channel.send(embed=embed)
            self.db.set_board(guild.id, "upcoming", channel.id, msg.id)
            try:
                await msg.pin()
            except discord.HTTPException:
                pass
        except discord.HTTPException:
            log.warning("could not post the upcoming-matches board")

    async def after_result(self, guild: discord.Guild, fid: int) -> None:
        """เรียกจาก /result หลังเชื่อมแมตช์ในตาราง → อัปเดตการ์ดและบอร์ด"""
        await self._edit_card(self.db.get_fixture(fid))
        await self.refresh_board(guild)

    async def _edit_card(self, fx) -> None:
        guild = self.bot.get_guild(fx["guild_id"])
        channel = self.bot.get_channel(fx["channel_id"]) if fx["channel_id"] else None
        if not guild or not isinstance(channel, discord.TextChannel) or not fx["message_id"]:
            return
        try:
            await channel.get_partial_message(fx["message_id"]).edit(
                embed=build_embed(guild, fx, self.db.fixture_rsvps(fx["id"])), view=build_view(fx))
        except discord.HTTPException:
            pass

    # ═════════════ แจ้งเตือน / Reminders ═════════════
    @tasks.loop(minutes=1)
    async def scheduler(self):
        now = _now()
        for fx in self.db.fixtures_needing_reminder(now, config.SCHEDULE_REMINDER_MINUTES * 60):
            self.db.mark_fixture_reminded(fx["id"])
            guild = self.bot.get_guild(fx["guild_id"])
            channel = self.bot.get_channel(fx["channel_id"]) if fx["channel_id"] else None
            if not guild or not isinstance(channel, discord.TextChannel):
                continue
            lang = _lang(fx)
            ready = [r for r in self.db.fixture_rsvps(fx["id"]) if r["status"] == "ready"]
            icon, label = type_label(fx["match_type"], lang)
            role = ping_role(guild)
            embed = make_embed(
                guild, "MATCH REMINDER", color=Color.GOLD,
                title=tx(lang, f"⏰  {label} เริ่ม {ts(fx['start_ts'], 'R')}!", f"⏰  {label} starts {ts(fx['start_ts'], 'R')}!"),
                description=(f"⚔️ **{club_name(guild)}** vs **{fx['opponent']}**" + (f"  ·  🎯 {fx['mode']}" if fx["mode"] else "")
                             + f"\n🕘 {ts(fx['start_ts'], 't')}\n\n"
                             f"⚽ **{tx(lang, 'พร้อมลงสนาม', 'Ready')} ({len(ready)}):** "
                             + (" ".join(f"<@{r['user_id']}>" for r in ready) or "—")
                             + "\n" + tx(lang, "ใครยังไม่ยืนยัน กดปุ่มที่การ์ดด้านบนด่วน!",
                                         "Haven't confirmed yet? Press a button on the card above now!")))
            try:
                await channel.send(
                    content=role.mention if role else None, embed=embed,
                    reference=channel.get_partial_message(fx["message_id"]) if fx["message_id"] else None,
                    mention_author=False, allowed_mentions=discord.AllowedMentions(roles=True, users=True))
            except discord.HTTPException:
                log.warning("fixture reminder #%s failed", fx["id"])

        for fx in self.db.fixtures_to_finish(now):          # ไม่มีใครบันทึกผลภายใน 3 ชม.
            self.db.set_fixture_status(fx["id"], "done")
            await self._edit_card(self.db.get_fixture(fx["id"]))
            guild = self.bot.get_guild(fx["guild_id"])
            if guild:
                await self.refresh_board(guild)

    @scheduler.before_loop
    async def _wait_ready(self):
        await self.bot.wait_until_ready()
        for guild in self.bot.guilds:          # รีเฟรชบอร์ด upcoming ตอนบอทเปิด (ให้เป็นข้อความอังกฤษใหม่)
            try:
                await self.refresh_board(guild)
            except Exception:
                log.exception("startup board refresh failed for %s", guild.id)

    # ═════════════ /noshow & /attendance ═════════════
    @app_commands.command(
        name="noshow",
        description=bi("Mark a 'Ready' player who didn't show up", "ทำเครื่องหมายคนที่กดพร้อมแต่ไม่มา"))
    @app_commands.describe(fixture=bi("Fixture # (pick from the list)", "เลข # ของตารางแข่ง (เลือกจากรายการ)"),
                           member=bi("The player", "นักเตะ"),
                           undo=bi("Undo the mark", "ยกเลิกเครื่องหมาย"))
    @lang_option
    @staff_only()
    async def noshow(self, interaction: discord.Interaction, fixture: int, member: discord.Member,
                     undo: bool = False, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        fx = self.db.get_fixture(fixture)
        if not fx or fx["guild_id"] != interaction.guild_id:
            return await send(interaction, embed=err(tx(lang, "ไม่พบแมตช์นี้", "Fixture not found.")))
        if not self.db.mark_noshow(fixture, member.id, not undo):
            return await send(interaction, embed=err(tx(
                lang, f"{member.mention} ไม่ได้กดพร้อมลงสนามในแมตช์นี้", f"{member.mention} didn't press Ready for this fixture.")))
        await self._edit_card(self.db.get_fixture(fixture))
        await send(interaction, embed=ok(tx(
            lang, f"{'ยกเลิกเครื่องหมาย' if undo else 'บันทึกว่าไม่มา'}: {member.mention} (แมตช์ #{fixture})",
            f"{'Cleared the no-show for' if undo else 'Marked as no-show:'} {member.mention} (fixture #{fixture})")))

    @noshow.autocomplete("fixture")
    async def _fixture_ac(self, interaction: discord.Interaction, current: str):
        rows = self.db._all("SELECT * FROM fixtures WHERE guild_id = ? AND status != 'cancelled'"
                            " ORDER BY start_ts DESC LIMIT 25", (interaction.guild_id,))
        out = []
        for r in rows:
            name = f"#{r['id']} vs {trunc(r['opponent'], 30)}"
            if current.strip().lower() in name.lower():
                out.append(app_commands.Choice(name=name, value=r["id"]))
        return out[:25]

    @app_commands.command(
        name="attendance",
        description=bi("Reliability board: who shows up after pressing Ready", "อันดับความน่าเชื่อถือ: กดพร้อมแล้วมาจริงไหม"))
    @lang_option
    async def attendance(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        rows = self.db.attendance(interaction.guild_id, _now())
        if not rows:
            return await send(interaction, embed=err(tx(
                lang, "ยังไม่มีข้อมูล — ข้อมูลเกิดจากปุ่มพร้อมลงสนามในแมตช์ที่แข่งไปแล้ว",
                "No data yet — it builds up from Ready presses on matches that have already kicked off.")))
        ranked = sorted(rows, key=lambda r: ((r["ready"] - (r["noshow"] or 0)) / r["ready"], r["ready"]), reverse=True)[:15]
        lines = []
        for i, r in enumerate(ranked):
            rate = (r["ready"] - (r["noshow"] or 0)) / r["ready"]
            rank = MEDALS[i] if i < 3 else f"`#{i + 1}`"
            lines.append(f"{rank} <@{r['user_id']}>  **{rate * 100:.0f}%**  `{bar(rate, 1, 8)}`  "
                         f"({r['ready'] - (r['noshow'] or 0)}/{r['ready']})")
        embed = make_embed(interaction.guild, "ATTENDANCE", color=Color.GOLD,
                           title=tx(lang, "🤝  ความน่าเชื่อถือของนักเตะ", "🤝  Player reliability"),
                           description="\n".join(lines))
        embed.set_footer(text=tx(lang, "มาจริง / กดพร้อม · สตาฟฟ์บันทึกคนไม่มาด้วย /noshow",
                                 "showed up / pressed Ready · staff log absences with /noshow"))
        await send(interaction, embed=embed, ephemeral=False)


def _now() -> int:
    return int(time.time())


async def setup(bot):
    await bot.add_cog(Schedule(bot))
