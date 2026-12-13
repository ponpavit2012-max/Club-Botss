"""
🛠️ คำสั่งทั่วไป — /help /setup-check /language  (General commands, Thai / English)
"""
from __future__ import annotations

from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils.guild import LANG_CHOICES, can_send, find_channel, find_role, is_staff, lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.theme import Color, club_name, err, guild_icon, make_embed, ok

# (หัวข้อ ไทย, หัวข้อ EN, เนื้อหา ไทย, เนื้อหา EN)
HELP_SECTIONS = [
    ("📅  ตารางแข่ง & เช็กชื่อ", "📅  Schedule & ready check",
     "`/schedule` สร้างแมตช์ลีก/สกริม → การ์ดลงห้อง schedule + บอร์ด upcoming-matches 🔒\n"
     "นักเตะกด ⚽ พร้อมลงสนาม / ❌ ไม่ว่าง · บอทแท็ก @Match Ping ก่อนเริ่ม · ปุ่ม 📋 สร้างไลน์อัพจากคนที่กดพร้อม\n"
     "`/noshow` บันทึกคนไม่มา 🔒  ·  `/attendance` อันดับความน่าเชื่อถือ",
     "`/schedule` adds a league match / scrim → card in #schedule + #upcoming-matches board 🔒\n"
     "Players press ⚽ Ready / ❌ Unavailable · the bot pings @Match Ping before kick-off · 📋 builds a lineup from the Ready list\n"
     "`/noshow` log a no-show 🔒  ·  `/attendance` reliability leaderboard"),
    ("🧠  แผนการเล่น & ไลน์อัพ", "🧠  Tactics & lineups",
     "`/tactic` แผนสำเร็จรูป + ตัวจริง (รูปสนาม) ลงห้อง tactics 🔒\n"
     "`/lineup` สร้างแผน 4 / 5 / 7 คน (รวมโกล) ให้นักเตะกดจองตำแหน่งเอง 🔒",
     "`/tactic` posts a preset formation + starting XI (pitch image) to #tactics 🔒\n"
     "`/lineup` builds a 4 / 5 / 7-a-side (GK included) plan; players book their own spot 🔒"),
    ("📈  ผลแข่ง & สถิติสโมสร", "📈  Results & club stats",
     "`/result` บันทึกผล (ใส่คนยิง แอสซิสต์ MOTM คลีนชีต/ผู้รักษาประตู) 🔒 — ปิดแมตช์ใน /schedule ให้เอง\n"
     "`/topscorer`  ·  `/clubstats`  ·  `/history`  ·  `/result-delete` 🔒\n"
     "`/h2h` สถิติเจอทีมนั้น  ·  `/league` ตารางลีก  ·  `/league-add` `/league-delete` 🔒\n"
     "`/digest` สรุปประจำสัปดาห์ 🔒 (โพสต์เองทุกสัปดาห์)",
     "`/result` logs a result (scorers, assists, MOTM, clean-sheet keeper) 🔒 — closes the fixture in /schedule\n"
     "`/topscorer`  ·  `/clubstats`  ·  `/history`  ·  `/result-delete` 🔒\n"
     "`/h2h` record vs an opponent  ·  `/league` standings  ·  `/league-add` `/league-delete` 🔒\n"
     "`/digest` weekly digest 🔒 (auto-posted every week)"),
    ("🏅  คัดตัวนักเตะ (Ticket)", "🏅  Player tryouts (tickets)",
     "`/setup-tryout` โพสต์ป้ายรับสมัคร + ปุ่ม Apply 🔒 → ผู้สมัครได้ห้องส่วนตัว `tryout-ชื่อ`\n"
     "ในห้อง: ✅ ผ่าน · ❌ ไม่ผ่าน · 📅 นัดทดสอบ · 🔒 ปิดห้อง (เก็บบันทึกแชท)\n"
     "🗓️ ผู้สมัครกด **เลือกเวลาทดสอบ** เองจากช่วงที่สตาฟฟ์เปิด → สตาฟฟ์กด รับได้/ไม่ได้\n"
     "`/tryout-slot-add` เปิดช่วงเวลา  ·  `/tryout-schedule` ดูใครจองช่วงไหน  ·  `/tryout-slot-delete` 🔒\n"
     "`/tryout-pass` `/tryout-fail` ใช้แทนปุ่มได้ 🔒",
     "`/setup-tryout` posts the sign-up panel + Apply button 🔒 → each applicant gets a private `tryout-name` room\n"
     "In the room: ✅ Pass · ❌ Fail · 📅 Book trial · 🔒 Close (chat transcript saved)\n"
     "🗓️ Applicants press **Pick a trial time** from the slots staff opened → staff accept / decline\n"
     "`/tryout-slot-add` open a slot  ·  `/tryout-schedule` who booked what  ·  `/tryout-slot-delete` 🔒\n"
     "`/tryout-pass` `/tryout-fail` work as alternatives to the buttons 🔒"),
    ("🎮  หาทีมอุ่นเครื่อง & ซ้อม", "🎮  Scrims & training",
     "`/scrim` ประกาศหาคู่ซ้อม + แท็ก @Scrim Ping 🔒  ·  `/training` นัดซ้อม มา/ไม่แน่ใจ/ไม่ว่าง 🔒",
     "`/scrim` posts a scrim request + pings @Scrim Ping 🔒  ·  `/training` schedules training (going / maybe / can't) 🔒"),
    ("📅  สถานะความพร้อม", "📅  Availability",
     "`/availability` ตั้งสถานะ พร้อม/พัก/ไม่อยู่ สำหรับวันนี้\n`/availability-board` สร้างบอร์ดสถานะประจำวัน 🔒 · `/availability-refresh` รีเฟรชบอร์ด 🔒",
     "`/availability` set Ready/Resting/Away for today\n`/availability-board` create the daily board 🔒 · `/availability-refresh` refresh the board 🔒"),
    ("📜  นักเตะ", "📜  Players",
     "`/roster` ทำเนียบ  ·  `/profile` โปรไฟล์\n"
     "`/roster-set` `/roster-remove` แก้ทำเนียบ 🔒  ·  `/motm-vote` โหวตนักเตะยอดเยี่ยมประจำเดือน 🔒\n"
     "คลิกขวาที่ชื่อ → Apps → **ดูการ์ดนักเตะ** (โปรไฟล์)",
     "`/roster` squad  ·  `/profile` profile\n"
     "`/roster-set` `/roster-remove` edit the roster 🔒  ·  `/motm-vote` Player of the Month poll 🔒\n"
     "Right-click a name → Apps → **Player Card** (profile)"),
    ("🧰  แอดมิน", "🧰  Admin tools",
     "`/setup-server` สร้างห้อง/ยศ/สิทธิ์ให้ครบ (ดูตัวอย่างก่อน)  ·  `/role-panel` แผงปุ่มรับยศแจ้งเตือน\n"
     "`/backup` สำรองฐานข้อมูล (บอทสำรองเองทุกวัน)  ·  `/setup-check` ตรวจการตั้งค่า 🔒",
     "`/setup-server` creates channels/roles/permissions (preview first)  ·  `/role-panel` self-service ping roles\n"
     "`/backup` back up the database (auto-backup daily)  ·  `/setup-check` verify the setup 🔒"),
    ("🌐  ภาษา", "🌐  Language",
     "ทุกคำสั่งมีตัวเลือก `language` (ไทย / English) · ตั้งภาษาเริ่มต้นของคุณด้วย `/language`\n"
     "สตาฟฟ์ตั้งภาษาของทั้งเซิร์ฟเวอร์ได้ด้วย `/language scope:Server`",
     "Every command has a `language` option (ไทย / English) · set your own default with `/language`\n"
     "Staff can set the server default with `/language scope:Server`"),
]


class General(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    @app_commands.command(name="help", description=bi("Guide to all club bot commands", "คู่มือคำสั่งทั้งหมดของบอทสโมสร"))
    @lang_option
    async def help(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        guild = interaction.guild
        embed = make_embed(
            guild, "HELP", title=tx(lang, "⚽  คู่มือบอทสโมสร", "⚽  Club bot guide"), color=Color.BRAND,
            description=tx(lang,
                           f"ทุกอย่างที่ **{club_name(guild)}** ใช้จัดการทีม อยู่ในคำสั่งเดียว\n"
                           "🔒 = เฉพาะสตาฟฟ์ / โค้ช / กัปตัน",
                           f"Everything **{club_name(guild)}** uses to run the team, in one place.\n"
                           "🔒 = staff / coach / captain only"))
        for th_n, en_n, th_v, en_v in HELP_SECTIONS:
            embed.add_field(name=tx(lang, th_n, en_n), value=tx(lang, th_v, en_v), inline=False)
        if guild_icon(guild):
            embed.set_thumbnail(url=guild_icon(guild))
        embed.set_footer(text=tx(lang, "แอดมิน: ใช้ /setup-check เพื่อตรวจว่าบอทเจอห้องและยศครบ",
                                 "Admins: run /setup-check to verify the bot can find all channels and roles"))
        await send(interaction, embed=embed)

    @app_commands.command(name="language", description=bi("Set the bot's default language (ไทย / English)", "ตั้งภาษาเริ่มต้นของบอท"))
    @app_commands.describe(language=bi("Language", "ภาษา"),
                           scope=bi("Just me (default) or the whole server (staff)", "แค่ฉัน (ค่าเริ่มต้น) หรือทั้งเซิร์ฟเวอร์ (สตาฟฟ์)"))
    @app_commands.choices(language=LANG_CHOICES, scope=[
        app_commands.Choice(name="👤 Me · ฉัน", value="me"),
        app_commands.Choice(name="🏠 Server · ทั้งเซิร์ฟเวอร์ (staff)", value="server"),
    ])
    async def language(self, interaction: discord.Interaction, language: app_commands.Choice[str],
                       scope: Optional[app_commands.Choice[str]] = None):
        lang = language.value
        if scope and scope.value == "server":
            if not is_staff(interaction.user):
                return await send(interaction, embed=err(tx(
                    lang, "คำสั่งนี้สำหรับ **สตาฟฟ์ / โค้ช / กัปตัน** เท่านั้น",
                    "Only **staff / coach / captain** can set the server language.")))
            self.db.set_guild_lang(interaction.guild_id, lang)
            msg = tx(lang, "ตั้งภาษาเริ่มต้นของเซิร์ฟเวอร์เป็น **ไทย** แล้ว (คนที่ตั้งภาษาเองไว้จะใช้ภาษาของตัวเอง)",
                     "Server default language set to **English** (members with their own setting keep it).")
        else:
            self.db.set_user_lang(interaction.user.id, lang)
            msg = tx(lang, "ตั้งภาษาของคุณเป็น **ไทย** แล้ว", "Your language is now **English**.")
        await send(interaction, embed=ok(msg))

    @app_commands.command(name="setup-check", description=bi("Check the bot can see channels/roles and has permissions", "ตรวจว่าบอทเจอห้อง/ยศ และมีสิทธิ์ครบไหม"))
    @lang_option
    @staff_only()
    async def setup_check(self, interaction: discord.Interaction,
                          language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        guild = interaction.guild
        me = guild.me
        problems = 0

        ch_lines = []
        for key, (keyword, _) in config.CHANNELS.items():
            ch = find_channel(guild, key)
            if ch is None:
                optional = key in config.OPTIONAL_CHANNELS
                note = tx(lang, " (ไม่บังคับ)", " (optional)") if optional else ""
                ch_lines.append(f"{'➖' if optional else '❌'} `{keyword}` — {tx(lang, 'ไม่พบ', 'not found')}{note}")
                problems += 0 if optional else 1
            elif not can_send(ch, me):
                ch_lines.append(f"⚠️ {ch.mention} — " + tx(lang, "บอทส่งข้อความ/Embed ไม่ได้",
                                                           "the bot can't send messages/embeds here"))
                problems += 1
            else:
                ch_lines.append(f"✅ {ch.mention}")

        role_lines = []
        for key, (name, _) in config.ROLES.items():
            role = find_role(guild, key)
            if role is None:
                optional = key in config.OPTIONAL_ROLES
                note = tx(lang, " (ไม่บังคับ — ใช้ Main Team Players แทน)", " (optional — Main Team Players is used instead)") if optional else ""
                role_lines.append(f"{'➖' if optional else '❌'} `{name}` — {tx(lang, 'ไม่พบ', 'not found')}{note}")
                problems += 0 if optional else 1
            elif role >= me.top_role:
                role_lines.append(f"⚠️ {role.mention} — " + tx(
                    lang, "อยู่สูงกว่ายศบอท (ลากยศบอทขึ้นไปเหนือยศนี้)",
                    "is above the bot's role (drag the bot's role above it)"))
                problems += 1
            else:
                role_lines.append(f"✅ {role.mention}")

        perm_lines = []
        for perm, label in (("manage_roles", "Manage Roles"), ("manage_channels", "Manage Channels (tickets)"),
                            ("embed_links", "Embed Links"), ("attach_files", "Attach Files (images)"),
                            ("send_messages", "Send Messages"), ("mention_everyone", "Mention roles")):
            has = getattr(me.guild_permissions, perm)
            perm_lines.append(f"{'✅' if has else '❌'} {label}")
            if not has and perm != "mention_everyone":
                problems += 1

        color = Color.WIN if problems == 0 else Color.DRAW
        summary = (tx(lang, "พร้อมใช้งานครบทุกระบบ 🎉", "Everything is ready 🎉") if problems == 0
                   else tx(lang, f"พบ **{problems}** จุดที่ต้องแก้", f"Found **{problems}** thing(s) to fix"))
        embed = make_embed(guild, "SETUP CHECK", title=tx(lang, "🛠️  ตรวจการตั้งค่า", "🛠️  Setup check"),
                           description=summary, color=color)
        embed.add_field(name=tx(lang, "📺  ห้อง", "📺  Channels"), value="\n".join(ch_lines), inline=False)
        embed.add_field(name=tx(lang, "🎭  ยศ", "🎭  Roles"), value="\n".join(role_lines), inline=True)
        embed.add_field(name=tx(lang, "🔑  สิทธิ์บอท", "🔑  Bot permissions"), value="\n".join(perm_lines), inline=True)
        embed.set_footer(text=tx(lang, "ขาดห้อง/ยศ? ลอง /setup-server · ชื่อไม่ตรง? ใส่ ID ในไฟล์ .env ได้เลย",
                                 "Missing channels/roles? Try /setup-server · names don't match? Put the IDs in your .env"))
        await send(interaction, embed=embed)


async def setup(bot):
    await bot.add_cog(General(bot))
