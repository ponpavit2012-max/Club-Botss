"""ตารางแข่งขัน + RSVP + แจ้งเตือนก่อนแข่ง (persistent SQLite-backed buttons)."""
from __future__ import annotations

import logging
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
from utils.guild import find_channel, find_role, is_staff, lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.parsing import TimeParseError, parse_time
from utils.theme import Color, make_embed, ok, err, ts, trunc

log = logging.getLogger("clubbot.schedule")


def _now() -> int:
    return int(time.time())


def _match_label(kind: str, lang: str) -> str:
    labels = {
        "league": ("🏆 ลีก / League Match", "🏆 League Match"),
        "scrim": ("🎮 สกริม / Scrim", "🎮 Scrim"),
        "friendly": ("🤝 อุ่นเครื่อง / Friendly", "🤝 Friendly"),
    }
    return labels[kind][1 if lang == "en" else 0]


def build_embed(guild: discord.Guild, match, rsvps) -> discord.Embed:
    lang = match["lang"] or "th"
    ready = [r for r in rsvps if r["status"] == "ready"]
    unavailable = [r for r in rsvps if r["status"] == "unavailable"]
    embed = make_embed(guild, "MATCH SCHEDULE", title=f"⚽  {match['opponent']}",
                       description=tx(lang, "เตรียมตัวลงสนาม! รายละเอียดการแข่งขันอยู่ด้านล่าง",
                                       "Get ready for match day! Match details are below."),
                       color=Color.GOLD)
    embed.add_field(name=tx(lang, "🏷️ ประเภทแมตช์", "🏷️ Match type"),
                    value=_match_label(match["match_type"], lang), inline=True)
    embed.add_field(name=tx(lang, "🕒 วันและเวลา", "🕒 Date & time"),
                    value=f"{ts(match['start_ts'], 'F')}\n{ts(match['start_ts'], 'R')}", inline=True)
    embed.add_field(name=tx(lang, "🧠 โหมด / แผนการเล่น", "🧠 Mode / game plan"),
                    value=match["game_plan"], inline=True)
    embed.add_field(name=tx(lang, f"⚽ พร้อมลงสนาม ({len(ready)})", f"⚽ Ready ({len(ready)})"),
                    value="\n".join(f"<@{r['user_id']}>" for r in ready) or "—", inline=True)
    embed.add_field(name=tx(lang, f"❌ ไม่ว่าง ({len(unavailable)})", f"❌ Unavailable ({len(unavailable)})"),
                    value="\n".join(f"<@{r['user_id']}>" for r in unavailable) or "—", inline=True)
    embed.add_field(name=tx(lang, "📊 สถานะเช็กชื่อ", "📊 RSVP status"),
                    value=tx(lang, f"ยืนยันแล้ว {len(ready) + len(unavailable)} คน",
                             f"{len(ready) + len(unavailable)} responses"), inline=True)
    if match["status"] == "cancelled":
        embed.color = Color.MUTED
        embed.description = tx(lang, "~~แมตช์นี้ถูกยกเลิกแล้ว~~", "~~This match has been cancelled.~~")
    elif match["status"] == "completed":
        embed.color = Color.MUTED
        embed.description = tx(lang, "แมตช์นี้เริ่มตามกำหนดแล้ว ปิดรับการยืนยันความพร้อม",
                               "This match has started; RSVP is now closed.")
    embed.set_footer(text=tx(lang, f"Match #{match['id']}  •  กดปุ่มเพื่ออัปเดตสถานะของคุณ",
                             f"Match #{match['id']}  •  Use the buttons to update your RSVP"))
    return embed


def build_view(match) -> discord.ui.View | None:
    if match["status"] != "scheduled":
        return None
    view = discord.ui.View(timeout=None)
    view.add_item(ScheduleButton(match["id"], "ready", "พร้อมลงสนาม", "⚽", discord.ButtonStyle.success))
    view.add_item(ScheduleButton(match["id"], "unavailable", "ไม่ว่าง", "❌", discord.ButtonStyle.danger))
    return view


class ScheduleButton(discord.ui.DynamicItem[discord.ui.Button],
                     template=r"matchschedule:(?P<sid>\d+):(?P<act>ready|unavailable)"):
    def __init__(self, sid: int, act: str, label: str | None = None,
                 emoji: str | None = None, style: discord.ButtonStyle = discord.ButtonStyle.secondary):
        super().__init__(discord.ui.Button(label=label, emoji=emoji, style=style,
                                            custom_id=f"matchschedule:{sid}:{act}"))
        self.sid, self.act = sid, act

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(int(match["sid"]), match["act"])

    async def callback(self, interaction: discord.Interaction):
        cog: MatchSchedule = interaction.client.get_cog("MatchSchedule")
        await cog.handle_rsvp(interaction, self.sid, self.act)


class MatchSchedule(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = bot.db
        self._last_board_refresh = 0

    async def cog_load(self):
        self.bot.add_dynamic_items(ScheduleButton)
        self.reminder_loop.start()

    async def cog_unload(self):
        self.bot.remove_dynamic_items(ScheduleButton)
        self.reminder_loop.cancel()

    @app_commands.command(name="schedule", description=bi("Create a match schedule", "สร้างตารางแข่งขัน"))
    @app_commands.describe(
        match_type=bi("League match, scrim or friendly", "ประเภทแมตช์"),
        opponent=bi("Opponent team name", "ชื่อทีมคู่แข่ง"),
        time=bi("e.g. 21:00, tomorrow 20:30, 25/12 21:00", "เวลา เช่น 21:00 หรือ พรุ่งนี้ 20:30"),
        game_plan=bi("Mode / formation / game plan", "โหมด / แผนการเล่น"),
        reminder=bi("Reminder lead time", "แจ้งเตือนก่อนแข่งกี่นาที"),
    )
    @app_commands.choices(
        match_type=[app_commands.Choice(name="🏆 League Match", value="league"),
                    app_commands.Choice(name="🎮 Scrim", value="scrim"),
                    app_commands.Choice(name="🤝 Friendly", value="friendly")],
        reminder=[app_commands.Choice(name="30 minutes", value=30),
                  app_commands.Choice(name="15 minutes", value=15)],
    )
    @lang_option
    @staff_only()
    async def schedule(self, interaction: discord.Interaction,
                       match_type: app_commands.Choice[str], opponent: str, time: str,
                       game_plan: str, reminder: app_commands.Choice[int] | None = None,
                       language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        try:
            start = parse_time(time, config.TZ, lang=lang)
        except TimeParseError as exc:
            return await send(interaction, embed=err(str(exc)))
        if int(start.timestamp()) <= _now():
            return await send(interaction, embed=err(tx(lang, "เวลานี้ผ่านไปแล้ว กรุณาระบุเวลาในอนาคต",
                                                        "That time is in the past. Choose a future time.")))
        guild = interaction.guild
        channel = find_channel(guild, "schedule")
        if not isinstance(channel, discord.TextChannel):
            return await send(interaction, embed=err(tx(lang, "ไม่พบห้อง 📅 | schedule กรุณาสร้างห้องหรือกำหนด CH_SCHEDULE ใน .env",
                                                        "Couldn't find 📅 | schedule. Create it or set CH_SCHEDULE in .env.")))
        sid = self.db.add_schedule(guild.id, channel.id, trunc(opponent.strip(), 80), match_type.value,
                                   int(start.timestamp()), trunc(game_plan.strip(), 100), interaction.user.id,
                                   reminder.value if reminder else 30, lang)
        match = self.db.get_schedule(sid)
        msg = await channel.send(embed=build_embed(guild, match, []), view=build_view(match))
        self.db.set_schedule_message(sid, channel.id, msg.id)
        await self.update_upcoming(guild)
        await send(interaction, embed=ok(tx(lang, f"สร้างตารางแข่ง #{sid} แล้ว: {msg.jump_url}",
                                            f"Created match schedule #{sid}: {msg.jump_url}")))

    @app_commands.command(name="schedule-cancel", description=bi("Cancel a scheduled match", "ยกเลิกตารางแข่งขัน"))
    @app_commands.describe(match_id=bi("Schedule ID shown in the match card", "หมายเลข Match ID บนการ์ดตารางแข่ง"))
    @lang_option
    @staff_only()
    async def schedule_cancel(self, interaction: discord.Interaction, match_id: app_commands.Range[int, 1],
                              language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        match = self.db.get_schedule(match_id)
        if not match or match["guild_id"] != interaction.guild_id or match["status"] != "scheduled":
            return await send(interaction, embed=err(tx(lang, "ไม่พบตารางแข่งที่ยังเปิดอยู่ด้วย ID นี้",
                                                        "No active schedule found with that ID.")))
        self.db.set_schedule_status(match_id, "cancelled")
        await self.edit_match(match_id)
        await self.update_upcoming(interaction.guild)
        await send(interaction, embed=ok(tx(lang, f"ยกเลิกตารางแข่ง #{match_id} แล้ว",
                                            f"Cancelled schedule #{match_id}.")))

    async def handle_rsvp(self, interaction: discord.Interaction, sid: int, status: str):
        match = self.db.get_schedule(sid)
        if not match or match["guild_id"] != interaction.guild_id or match["status"] != "scheduled":
            return await send(interaction, embed=err(tx(resolve(self.db, interaction),
                                                        "แมตช์นี้ปิดรับการยืนยันแล้ว", "This match is no longer accepting RSVPs.")))
        member = interaction.user
        main_role = find_role(interaction.guild, "main_team")
        is_main = isinstance(member, discord.Member) and (
            (main_role is not None and main_role in member.roles)
            or self.db.get_roster_member(interaction.guild_id, member.id) is not None
        )
        if not is_main and not is_staff(member):
            return await send(interaction, embed=err(tx(match["lang"],
                                                        "ปุ่มนี้สำหรับนักเตะ Main Team เท่านั้น",
                                                        "Only Main Team players can RSVP.")))
        self.db.set_schedule_rsvp(sid, member.id, status)
        await self.refresh_card(interaction, sid)

    async def refresh_card(self, interaction: discord.Interaction, sid: int):
        match = self.db.get_schedule(sid)
        rsvps = self.db.schedule_rsvps(sid)
        await interaction.response.edit_message(embed=build_embed(interaction.guild, match, rsvps),
                                                view=build_view(match))

    async def edit_match(self, sid: int):
        match = self.db.get_schedule(sid)
        if not match:
            return
        guild = self.bot.get_guild(match["guild_id"])
        channel = self.bot.get_channel(match["channel_id"])
        if not guild or not isinstance(channel, discord.TextChannel) or not match["message_id"]:
            return
        try:
            await channel.get_partial_message(match["message_id"]).edit(
                embed=build_embed(guild, match, self.db.schedule_rsvps(sid)), view=build_view(match))
        except discord.HTTPException:
            log.exception("Unable to edit match schedule #%s", sid)

    async def update_upcoming(self, guild: discord.Guild):
        channel = find_channel(guild, "upcoming_matches")
        if not isinstance(channel, discord.TextChannel):
            return
        matches = self.db.upcoming_schedules(guild.id, _now(), 5)
        embed = make_embed(guild, "UPCOMING MATCHES", title="⏳  Upcoming Matches",
                           description=tx(config.DEFAULT_LANG, "คิวการแข่งขันถัดไป", "Next scheduled matches"),
                           color=Color.BRAND)
        if matches:
            for m in matches:
                embed.add_field(name=f"#{m['id']} · {m['opponent']} · {_match_label(m['match_type'], m['lang'])}",
                                value=f"{ts(m['start_ts'], 'F')}  ·  {m['game_plan']}", inline=False)
        else:
            embed.description = tx(config.DEFAULT_LANG, "ยังไม่มีแมตช์ที่กำลังจะมาถึง", "No upcoming matches.")
        board = self.db.get_schedule_board(guild.id)
        try:
            if board and board["channel_id"] == channel.id:
                try:
                    msg = await channel.fetch_message(board["message_id"])
                    await msg.edit(embed=embed)
                    return
                except discord.NotFound:
                    pass
            msg = await channel.send(embed=embed)
            self.db.set_schedule_board(guild.id, channel.id, msg.id)
        except discord.HTTPException:
            log.exception("Unable to update upcoming matches board in guild %s", guild.id)

    @tasks.loop(minutes=1)
    async def reminder_loop(self):
        now = _now()
        for match in self.db.all_due_schedules(now):
            # mark first to avoid duplicate pings after transient failures/restarts
            self.db.mark_schedule_reminded(match["id"])
            channel = self.bot.get_channel(match["channel_id"])
            if not isinstance(channel, discord.TextChannel):
                continue
            guild = channel.guild
            ping_role = find_role(guild, "match_ping") or find_role(guild, "main_team")
            mentions = ping_role.mention if ping_role else ""
            lang = match["lang"] or "th"
            embed = make_embed(guild, "MATCH REMINDER", title=tx(lang, "⏰  ใกล้ถึงเวลาแข่งขันแล้ว!",
                                                                   "⏰  Match starts soon!"),
                               description=(f"⚔️ **{match['opponent']}**\n"
                                            f"🕒 {ts(match['start_ts'], 'F')} ({ts(match['start_ts'], 'R')})\n"
                                            f"🧠 {match['game_plan']}\n"
                                            + tx(lang, "เตรียมตัวเข้าห้องแข่งขันได้เลย! 🔥",
                                                 "Get ready and join the match lobby! 🔥")), color=Color.GOLD)
            try:
                await channel.send(content=mentions, embed=embed,
                                   allowed_mentions=discord.AllowedMentions(roles=True))
            except discord.HTTPException:
                log.exception("Unable to send reminder for match #%s", match["id"])

        for match in self.db.schedules_to_complete(now):
            self.db.set_schedule_status(match["id"], "completed")
            await self.edit_match(match["id"])

        if now - self._last_board_refresh >= 300:
            self._last_board_refresh = now
            for guild in self.bot.guilds:
                await self.update_upcoming(guild)

    @reminder_loop.before_loop
    async def before_reminder_loop(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(MatchSchedule(bot))
