"""
🏅 ระบบคัดตัว Ticket ส่วนตัว — /setup-tryout /tryout-pass /tryout-fail  (Private tryout tickets, Thai / English)

กดสมัคร → ฟอร์ม → บอทสร้างห้อง tryout-ชื่อ (เห็นเฉพาะผู้สมัคร + Staff) แปะใบสมัครเต็ม + ปุ่ม ผ่าน / ไม่ผ่าน / นัดทดสอบ / ปิดห้อง
+ แจ้งหน้าห้อง tryouts แค่ชื่อกับตำแหน่ง · ผ่าน → ถอด Trialists ใส่ Main Team Players เข้าทำเนียบ ประกาศผล
Apply → modal → bot opens a private ticket room (applicant + staff only) with the full application and decision buttons,
and posts only the name + position publicly in #tryouts.
"""
from __future__ import annotations

import asyncio
import io
import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
from utils.guild import (can_send, find_category, find_channel, find_role, guild_lang, is_staff, lang_option,
                         log_event, send, slugify, staff_only, staff_roles)
from utils.i18n import bi, norm, resolve, tx
from utils.parsing import TimeParseError, parse_time
from utils.theme import Color, club_name, err, make_embed, ok, trunc, ts

log = logging.getLogger("clubbot.tryouts")


class TryoutError(Exception):
    pass


def _ch_mention(guild, key: str, fallback: str) -> str:
    ch = find_channel(guild, key)
    return ch.mention if ch else f"#{fallback}"


# ═════════════════════ หน้าตา / Look ═════════════════════
STATUS_LINE = {  # (ไทย, English)
    "pending": ("🟡 **รอพิจารณา**", "🟡 **Pending review**"),
    "passed": ("🟢 **ผ่านการคัดเลือก**", "🟢 **Passed**"),
    "failed": ("🔴 **ไม่ผ่านรอบนี้**", "🔴 **Not passed this round**"),
}


def application_embed(guild, app, member: discord.abc.User | None, lang: str = "th") -> discord.Embed:
    color = {"pending": Color.PURPLE, "passed": Color.WIN, "failed": Color.MUTED}[app["status"]]
    th_s, en_s = STATUS_LINE[app["status"]]
    desc = (tx(lang, f"<@{app['user_id']}> ส่งใบสมัครเข้ามาแล้ว!", f"<@{app['user_id']}> submitted an application!")
            + f"\n> {tx(lang, 'สถานะ', 'Status')}: {tx(lang, th_s, en_s)}")
    if app["reviewed_by"]:
        desc += tx(lang, f" โดย <@{app['reviewed_by']}>", f" by <@{app['reviewed_by']}>")
    embed = make_embed(guild, "TRYOUT APPLICATION",
                       title=tx(lang, f"📝  ใบสมัครคัดตัว #{app['id']}", f"📝  Tryout application #{app['id']}"),
                       description=desc, color=color)
    embed.add_field(name=tx(lang, "🎮  ชื่อในเกม", "🎮  In-game name"), value=app["ign"] or "—", inline=True)
    embed.add_field(name=tx(lang, "📍  ตำแหน่ง", "📍  Position"), value=app["position"] or "—", inline=True)
    embed.add_field(name=tx(lang, "🕘  เวลาว่าง", "🕘  Availability"), value=app["availability"] or "—", inline=True)
    embed.add_field(name=tx(lang, "🏟️  ประสบการณ์ / ทีมเก่า", "🏟️  Experience / previous teams"),
                    value=app["experience"] or "—", inline=False)
    embed.add_field(name=tx(lang, "💬  แนะนำตัว", "💬  About me"), value=app["about"] or "—", inline=False)
    if app["note"]:
        embed.add_field(name=tx(lang, "📝  หมายเหตุสตาฟฟ์", "📝  Staff note"), value=app["note"], inline=False)
    if member:
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name=tx(lang, "📅  บัญชีสร้างเมื่อ", "📅  Account created"),
                        value=ts(member.created_at, "R"), inline=True)
    if app["trial_ts"]:
        embed.add_field(name=tx(lang, "📅  นัดทดสอบฝีเท้า", "📅  Trial session"),
                        value=f"{ts(app['trial_ts'], 'F')}\n{ts(app['trial_ts'], 'R')}", inline=False)
    embed.set_footer(text=tx(lang, "ห้องนี้เห็นเฉพาะผู้สมัครกับสตาฟฟ์ · ใช้ปุ่มด้านล่างตัดสินผล",
                             "Only the applicant and staff can see this room · use the buttons below"))
    return embed


def review_view(app_id: int, lang: str = "th", status: str = "pending") -> discord.ui.View:
    """pending → ผ่าน / ไม่ผ่าน / นัดทดสอบ / ปิดห้อง · ตัดสินแล้ว → เหลือแค่ปิดห้อง"""
    view = discord.ui.View(timeout=None)
    if status == "pending":
        view.add_item(ReviewButton("pass", app_id, lang))
        view.add_item(ReviewButton("fail", app_id, lang))
        view.add_item(ReviewButton("appt", app_id, lang))
        from cogs.tryout_schedule import SlotPickButton      # ปุ่มให้ผู้สมัครเลือกเวลาเอง
        view.add_item(SlotPickButton(app_id, lang))
    view.add_item(ReviewButton("close", app_id, lang))
    return view


# ═════════════════════ ปุ่ม & ฟอร์ม / Buttons & forms ═════════════════════
class ApplyButton(discord.ui.DynamicItem[discord.ui.Button], template=r"tryout:apply(?::(?P<lang>th|en))?"):
    """custom_id = tryout:apply:th / tryout:apply:en (ป้ายเก่า tryout:apply ก็ยังใช้ได้)"""

    def __init__(self, lang: str | None = None):
        label = tx(lang, "สมัครคัดตัว", "Apply for tryouts")
        cid = f"tryout:apply:{lang}" if lang else "tryout:apply"
        super().__init__(discord.ui.Button(label=label, emoji="📝", style=discord.ButtonStyle.success, custom_id=cid))
        self.lang = lang

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(match["lang"])

    async def callback(self, interaction: discord.Interaction):
        lang = self.lang or resolve(interaction.client.db, interaction)
        await interaction.response.send_modal(ApplicationModal(lang))


class ApplicationModal(discord.ui.Modal):
    def __init__(self, lang: str):
        super().__init__(title=tx(lang, "📝 ใบสมัครคัดตัวนักเตะ", "📝 Tryout application"))
        self.lang = lang
        self.ign = discord.ui.TextInput(label=tx(lang, "ชื่อในเกม (IGN)", "In-game name (IGN)"), max_length=32,
                                        placeholder=tx(lang, "เช่น MarkTheBeast", "e.g. MarkTheBeast"))
        self.position = discord.ui.TextInput(label=tx(lang, "ตำแหน่งที่ถนัด", "Preferred position"), max_length=30,
                                             placeholder=tx(lang, "เช่น ST, CM, CB, GK", "e.g. ST, CM, CB, GK"))
        self.availability = discord.ui.TextInput(
            label=tx(lang, "เวลาที่ว่างซ้อม", "Availability for training"), max_length=100,
            placeholder=tx(lang, "เช่น จ-ศ 20:00-23:00", "e.g. Mon–Fri 20:00-23:00"))
        self.experience = discord.ui.TextInput(
            label=tx(lang, "ประสบการณ์ / ทีมเก่า", "Experience / previous teams"),
            style=discord.TextStyle.paragraph, required=False, max_length=400)
        self.about = discord.ui.TextInput(
            label=tx(lang, "แนะนำตัวสั้นๆ", "Short introduction"),
            style=discord.TextStyle.paragraph, required=False, max_length=400)
        for item in (self.ign, self.position, self.availability, self.experience, self.about):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        cog: Tryouts = interaction.client.get_cog("Tryouts")
        await cog.handle_application(interaction, self)


class ReviewButton(discord.ui.DynamicItem[discord.ui.Button],
                   template=r"tryout:(?P<act>pass|fail|appt|close):(?P<aid>\d+)"):
    LOOK = {  # act: (emoji, ไทย, English, style)
        "pass":  ("✅", "ผ่านคัดตัว", "Pass", discord.ButtonStyle.success),
        "fail":  ("❌", "ไม่ผ่าน", "Fail", discord.ButtonStyle.danger),
        "appt":  ("📅", "นัดทดสอบ", "Set trial", discord.ButtonStyle.primary),
        "close": ("🔒", "ปิดห้อง", "Close room", discord.ButtonStyle.secondary),
    }

    def __init__(self, act: str, app_id: int, lang: str = "th"):
        emoji, th_l, en_l, style = self.LOOK[act]
        super().__init__(discord.ui.Button(label=tx(lang, th_l, en_l), emoji=emoji, style=style,
                                           custom_id=f"tryout:{act}:{app_id}"))
        self.act, self.app_id = act, app_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(match["act"], int(match["aid"]))

    async def callback(self, interaction: discord.Interaction):
        lang = resolve(interaction.client.db, interaction)
        if not is_staff(interaction.user):
            return await send(interaction, embed=err(tx(
                lang, "เฉพาะสตาฟฟ์เท่านั้นที่ตัดสินผลคัดตัวได้", "Only staff can decide tryout results.")))
        cog: Tryouts = interaction.client.get_cog("Tryouts")
        if self.act == "close":
            return await cog.close_ticket(interaction, self.app_id, lang)
        if self.act == "appt":
            return await interaction.response.send_modal(AppointModal(self.app_id, lang))
        await interaction.response.send_modal(ReviewModal(self.act, self.app_id, lang))


class AppointModal(discord.ui.Modal):
    def __init__(self, app_id: int, lang: str = "th"):
        super().__init__(title=tx(lang, "📅 นัดวันทดสอบฝีเท้า", "📅 Schedule the trial"))
        self.app_id, self.lang = app_id, lang
        self.when = discord.ui.TextInput(
            label=tx(lang, "วัน-เวลา", "Date & time"), max_length=40,
            placeholder=tx(lang, "เช่น 21:00, พรุ่งนี้ 20:30, 25/12 21:00", "e.g. 21:00, tomorrow 20:30, 25/12 21:00"))
        self.note = discord.ui.TextInput(
            label=tx(lang, "รายละเอียด (ไม่บังคับ)", "Details (optional)"), required=False, max_length=200,
            style=discord.TextStyle.paragraph,
            placeholder=tx(lang, "เช่น เข้าห้องเสียง Tryout / เซิร์ฟเวอร์ SEA", "e.g. join the Tryout voice room / SEA server"))
        self.add_item(self.when)
        self.add_item(self.note)

    async def on_submit(self, interaction: discord.Interaction):
        lang = self.lang
        cog: Tryouts = interaction.client.get_cog("Tryouts")
        app = cog.db.get_application(self.app_id)
        if not app:
            return await send(interaction, embed=err(tx(lang, "ไม่พบใบสมัครนี้", "Application not found.")))
        try:
            when = parse_time(self.when.value, config.TZ, lang=lang)
        except TimeParseError as e:
            return await send(interaction, embed=err(str(e)))
        cog.db.set_trial(self.app_id, int(when.timestamp()))
        guild = interaction.guild
        embed = make_embed(
            guild, "TRYOUTS", color=Color.PURPLE, title=tx(lang, "📅  นัดทดสอบฝีเท้าแล้ว", "📅  Trial session scheduled"),
            description=(f"<@{app['user_id']}>\n🕘 {ts(when, 'F')}  ({ts(when, 'R')})"
                         + (f"\n> {trunc(self.note.value, 200)}" if self.note.value.strip() else "")))
        embed.set_footer(text=tx(lang, f"นัดโดย {interaction.user.display_name} · บอทจะเตือนก่อนเริ่ม",
                                 f"Set by {interaction.user.display_name} · the bot will remind you before it starts"))
        await interaction.response.send_message(content=f"<@{app['user_id']}>", embed=embed)
        await cog._update_app_message(guild, self.app_id, interaction.guild.get_member(app["user_id"]), note=None)


class ReviewModal(discord.ui.Modal):
    def __init__(self, act: str, app_id: int, lang: str = "th"):
        super().__init__(title=(tx(lang, "✅ ยืนยันผ่านการคัดตัว", "✅ Confirm: passed") if act == "pass"
                                else tx(lang, "❌ ยืนยันไม่ผ่าน", "❌ Confirm: not passed")))
        self.act, self.app_id, self.lang = act, app_id, lang
        if act == "pass":
            self.number = discord.ui.TextInput(label=tx(lang, "เบอร์เสื้อ (ไม่บังคับ)", "Shirt number (optional)"),
                                               required=False, max_length=2,
                                               placeholder=tx(lang, "เช่น 10", "e.g. 10"))
            self.add_item(self.number)
        self.note = discord.ui.TextInput(
            label=(tx(lang, "คอมเมนต์จากสตาฟฟ์", "Staff comment") if act == "pass"
                   else tx(lang, "เหตุผล (ส่งให้ผู้สมัครทาง DM)", "Reason (sent to the applicant by DM)")),
            style=discord.TextStyle.paragraph, required=False, max_length=300)
        self.add_item(self.note)

    async def on_submit(self, interaction: discord.Interaction):
        lang = self.lang
        cog: Tryouts = interaction.client.get_cog("Tryouts")
        app = cog.db.get_application(self.app_id)
        if not app:
            return await send(interaction, embed=err(tx(lang, "ไม่พบใบสมัครนี้", "Application not found.")))
        try:
            member = interaction.guild.get_member(app["user_id"]) or await interaction.guild.fetch_member(app["user_id"])
        except discord.NotFound:
            return await send(interaction, embed=err(tx(lang, "ผู้สมัครออกจากเซิร์ฟเวอร์ไปแล้ว",
                                                        "The applicant has left the server.")))
        await interaction.response.defer(ephemeral=True, thinking=True)
        applicant_lang = norm(app["lang"])  # ประกาศ/DM ใช้ภาษาที่ผู้สมัครเลือกตอนกดสมัคร
        try:
            if self.act == "pass":
                raw = self.number.value.strip()
                number = int(raw) if raw.isdigit() else None
                url = await cog.do_pass(interaction, member, lang=applicant_lang, number=number,
                                        note=self.note.value or None)
                await send(interaction, embed=ok(tx(lang, f"{member.mention} ผ่านการคัดเลือกแล้ว → {url}",
                                                    f"{member.mention} passed the tryout → {url}")))
            else:
                await cog.do_fail(interaction, member, lang=applicant_lang, reason=self.note.value or None,
                                  announce=False)
                await send(interaction, embed=ok(tx(
                    lang, f"บันทึกผลไม่ผ่านของ {member.mention} แล้ว (แจ้งทาง DM)",
                    f"Recorded {member.mention} as not passed (notified by DM).")))
        except TryoutError as e:
            await send(interaction, embed=err(str(e)))


# ═════════════════════ COG ═════════════════════
class Tryouts(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.bot.add_dynamic_items(ApplyButton, ReviewButton)
        self.trial_reminders.start()

    async def cog_unload(self):
        self.bot.remove_dynamic_items(ApplyButton, ReviewButton)
        self.trial_reminders.cancel()

    @tasks.loop(minutes=1)
    async def trial_reminders(self):
        """เตือนผู้สมัครก่อนถึงนัดทดสอบฝีเท้า / remind applicants before their trial"""
        import time as _t
        for app in self.db.trials_needing_reminder(int(_t.time()), config.SCHEDULE_REMINDER_MINUTES * 60):
            self.db.mark_trial_reminded(app["id"])
            channel = self.bot.get_channel(app["channel_id"]) if app["channel_id"] else None
            if not isinstance(channel, discord.TextChannel):
                continue
            lang = norm(app["lang"])
            embed = make_embed(channel.guild, "TRYOUTS", color=Color.GOLD,
                               title=tx(lang, f"⏰  นัดทดสอบฝีเท้าอีก {ts(app['trial_ts'], 'R')}!",
                                        f"⏰  Your trial starts {ts(app['trial_ts'], 'R')}!"),
                               description=tx(lang, "เตรียมตัวให้พร้อม แล้วเจอกัน 💪", "Get ready — see you there 💪"))
            try:
                await channel.send(content=f"<@{app['user_id']}>", embed=embed)
            except discord.HTTPException:
                log.warning("trial reminder #%s failed", app["id"])

    @trial_reminders.before_loop
    async def _wait_ready(self):
        await self.bot.wait_until_ready()

    # ── สมัคร / Apply ──
    def _ticket_overwrites(self, guild: discord.Guild, member: discord.Member) -> dict:
        talk = dict(view_channel=True, send_messages=True, read_message_history=True,
                    attach_files=True, embed_links=True)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(**talk),
            guild.me: discord.PermissionOverwrite(**talk, manage_channels=True, manage_messages=True),
        }
        for role in staff_roles(guild)[:90]:
            overwrites[role] = discord.PermissionOverwrite(**talk)
        return overwrites

    async def handle_application(self, interaction: discord.Interaction, form: ApplicationModal):
        lang = form.lang
        guild, member = interaction.guild, interaction.user
        main_role = find_role(guild, "main_team")
        if main_role and main_role in member.roles:
            return await send(interaction, embed=err(tx(lang, "คุณเป็นนักเตะ Main Team อยู่แล้ว 😄",
                                                        "You're already a Main Team player 😄")))
        if self.db.latest_application(guild.id, member.id, status="pending"):
            return await send(interaction, embed=err(tx(
                lang, "คุณมีใบสมัครที่รอพิจารณาอยู่แล้ว รอสตาฟฟ์ติดต่อกลับนะ",
                "You already have a pending application — staff will get back to you.")))

        await interaction.response.defer(ephemeral=True, thinking=True)

        # 1) ห้อง Ticket ส่วนตัว — สร้างก่อน ถ้าพลาดจะไม่เหลือข้อมูลค้าง
        try:
            ticket = await guild.create_text_channel(
                name=f"tryout-{slugify(member.name, str(member.id)[-4:])}",
                category=find_category(guild), overwrites=self._ticket_overwrites(guild, member),
                topic=f"Tryout ticket · {member} ({member.id})",
                reason=tx(lang, f"ใบสมัครคัดตัวของ {member}", f"Tryout application from {member}"))
        except discord.Forbidden:
            return await send(interaction, embed=err(tx(
                lang, "บอทสร้างห้องส่วนตัวไม่ได้ — ต้องมีสิทธิ์ **Manage Channels** (แจ้งแอดมินด้วยนะ)",
                "The bot can't create the private room — it needs **Manage Channels** (please tell an admin).")))
        except discord.HTTPException:
            return await send(interaction, embed=err(tx(
                lang, "สร้างห้องไม่สำเร็จ (หมวดอาจเต็ม) ลองใหม่หรือแจ้งสตาฟฟ์",
                "Couldn't create the room (the category may be full). Try again or tell staff.")))

        app_id = self.db.add_application(guild.id, member.id, form.ign.value.strip(), form.position.value.strip(),
                                         form.experience.value.strip(), form.availability.value.strip(),
                                         form.about.value.strip(), lang)

        role_note = ""
        trial_role = find_role(guild, "trialist")
        if trial_role:
            try:
                await member.add_roles(trial_role, reason=tx(lang, f"สมัครคัดตัว #{app_id}", f"Tryout application #{app_id}"))
            except discord.Forbidden:
                role_note = tx(lang, "\n⚠️ บอทให้ยศ Trialists ไม่ได้ (ยศบอทต่ำกว่า) — แจ้งสตาฟฟ์ด้วยนะ",
                               "\n⚠️ The bot couldn't give you the Trialists role (its role is lower) — please tell staff.")

        # 2) ข้อความแรกในห้อง: ใบสมัครเต็ม + ปุ่มตัดสินผล
        app = self.db.get_application(app_id)
        staff_mentions = " ".join(r.mention for r in staff_roles(guild)[:5] if not r.permissions.administrator) or ""
        intro = tx(lang,
                   f"{member.mention} ยินดีต้อนรับ! สตาฟฟ์จะคุยเรื่องวัน-เวลาทดสอบฝีเท้ากับคุณในห้องนี้ {staff_mentions}",
                   f"{member.mention} welcome! Staff will arrange your trial in this room. {staff_mentions}")
        msg = await ticket.send(content=intro, embed=application_embed(guild, app, member, lang),
                                view=review_view(app_id, lang),
                                allowed_mentions=discord.AllowedMentions(users=True, roles=True))
        self.db.set_application_message(app_id, ticket.id, msg.id)
        try:
            await msg.pin()
        except discord.HTTPException:
            pass

        # 3) หน้าห้อง tryouts: โชว์แค่ชื่อกับตำแหน่ง / public: name + position only
        tryout_ch = find_channel(guild, "tryouts")
        if can_send(tryout_ch, guild.me):
            notice = make_embed(                     # ประกาศสาธารณะเป็นอังกฤษเสมอ / public notice is always English
                guild, "TRYOUTS", color=Color.PURPLE, title="🥇  New tryout applicant!",
                description=(f"Welcome {member.mention} to the **{club_name(guild)}** tryouts!\n"
                             f"> 📍 Position: {trunc(form.position.value.strip(), 30).upper()}\n"
                             f"Staff will schedule your tryout in {ticket.mention} 💪"))
            notice.set_thumbnail(url=member.display_avatar.url)
            await tryout_ch.send(embed=notice)

        done = make_embed(
            guild, "TRYOUTS", color=Color.WIN, title=tx(lang, "✅  ส่งใบสมัครเรียบร้อย!", "✅  Application sent!"),
            description=tx(
                lang,
                f"เปิดห้องส่วนตัวของคุณแล้ว → {ticket.mention}\nคุณได้รับยศ **Trialists** แล้ว "
                f"ผลประกาศที่ {_ch_mention(guild, 'tryout_results', 'tryout-results')}{role_note}",
                f"Your private room is ready → {ticket.mention}\nYou've been given the **Trialists** role. "
                f"Results are posted in {_ch_mention(guild, 'tryout_results', 'tryout-results')}{role_note}"))
        await send(interaction, embed=done)

    async def _update_app_message(self, guild, app_id: int, member, note: str | None = None) -> None:
        """อัปเดตใบสมัครในห้อง Ticket (สถานะ/ปุ่ม) และแจ้งผลสั้นๆ ในห้อง"""
        app = self.db.get_application(app_id)
        if not app or not app["message_id"]:
            return
        channel = guild.get_channel(app["channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return
        lang = norm(app["lang"])
        try:
            await channel.get_partial_message(app["message_id"]).edit(
                embed=application_embed(guild, app, member, lang),
                view=review_view(app_id, lang, app["status"]))
            if note:
                await channel.send(embed=make_embed(guild, "TRYOUTS", description=note, color=Color.MUTED,
                                                    timestamp=False))
        except discord.HTTPException:
            pass

    # ── ปิดห้อง / Close ticket ──
    async def close_ticket(self, interaction: discord.Interaction, app_id: int, lang: str):
        app = self.db.get_application(app_id)
        if not app:
            return await send(interaction, embed=err(tx(lang, "ไม่พบใบสมัครนี้", "Application not found.")))
        if app["status"] == "pending":
            return await send(interaction, embed=err(tx(
                lang, "ตัดสินผลก่อนปิดห้อง — กด ✅ ผ่าน หรือ ❌ ไม่ผ่าน (ถ้าผู้สมัครถอนตัวให้กดไม่ผ่าน)",
                "Decide first — press ✅ Pass or ❌ Fail (if they withdrew, press Fail).")))
        channel = interaction.channel
        guild = interaction.guild
        await interaction.response.send_message(embed=make_embed(
            guild, "TRYOUTS", color=Color.MUTED, timestamp=False,
            description=tx(lang, f"🔒 {interaction.user.mention} ปิดห้องนี้ — จะถูกลบใน 5 วินาที",
                           f"🔒 {interaction.user.mention} closed this room — deleting in 5 seconds")))
        # เก็บ transcript ไว้ในห้อง staff-log ก่อนลบ / save a transcript to the staff log first
        lines = []
        try:
            async for m in channel.history(limit=1000, oldest_first=True):
                body = m.content or ""
                for e in m.embeds:
                    body += f" [embed: {e.title or e.description or ''}]"
                lines.append(f"[{m.created_at:%Y-%m-%d %H:%M}] {m.author.display_name}: {body}".replace("\n", " ⏎ "))
        except discord.HTTPException:
            pass
        embed = make_embed(guild, "STAFF LOG", color=Color.MUTED,
                           title=f"🔒 Ticket closed · {channel.name}",
                           description=f"<@{app['user_id']}> · {app['status']} · closed by {interaction.user.mention}")
        file = discord.File(io.BytesIO("\n".join(lines).encode("utf-8")), filename=f"transcript-{channel.name}.txt") if lines else None
        await log_event(guild, embed, file=file)
        await asyncio.sleep(5)
        try:
            await channel.delete(reason=f"Tryout ticket closed by {interaction.user}")
        except discord.HTTPException:
            pass

    # ── ผ่าน / Pass ──
    async def do_pass(self, interaction: discord.Interaction, member: discord.Member, *, lang: str = "th",
                      position: str | None = None, number: int | None = None, note: str | None = None) -> str:
        guild = interaction.guild
        main_role = find_role(guild, "main_team")
        trial_role = find_role(guild, "trialist")
        if not main_role:
            raise TryoutError(tx(lang, "ไม่พบยศ **Main Team Players** — สร้างยศนี้ หรือใส่ ROLE_MAIN_TEAM ใน .env",
                                 "Role **Main Team Players** not found — create it or set ROLE_MAIN_TEAM in .env"))
        if number is not None:
            if not 1 <= number <= 99:
                raise TryoutError(tx(lang, "เบอร์เสื้อต้องอยู่ระหว่าง 1–99", "Shirt number must be between 1 and 99."))
            owner = self.db.number_owner(guild.id, number)
            if owner and owner["user_id"] != member.id:
                raise TryoutError(tx(lang, f"เบอร์ {number} เป็นของ <@{owner['user_id']}> แล้ว",
                                     f"Number {number} already belongs to <@{owner['user_id']}>."))

        reason = tx(lang, f"ผ่านคัดตัวโดย {interaction.user}", f"Passed tryout (by {interaction.user})")
        try:
            if trial_role and trial_role in member.roles:
                await member.remove_roles(trial_role, reason=reason)
            await member.add_roles(main_role, reason=reason)
        except discord.Forbidden:
            raise TryoutError(tx(lang,
                                 "บอทจัดการยศไม่ได้ — ลากยศของบอทให้อยู่ **สูงกว่า** Main Team Players และ Trialists",
                                 "The bot can't manage roles — move the bot's role **above** Main Team Players and Trialists."))

        app = self.db.latest_application(guild.id, member.id)
        position = position or (app["position"] if app else None)
        self.db.upsert_roster(guild.id, member.id, number=number, position=position,
                              ign=app["ign"] if app else None)
        if app and app["status"] == "pending":
            self.db.set_application_status(app["id"], "passed", interaction.user.id, note)
            await self._update_app_message(guild, app["id"], member, note=tx(
                lang, f"✅ {member.mention} **ผ่านการคัดเลือก** (โดย {interaction.user.mention}) — กด 🔒 ปิดห้องเมื่อเสร็จ",
                f"✅ {member.mention} **passed** (by {interaction.user.mention}) — press 🔒 Close room when done"))

        roster = self.db.get_roster_member(guild.id, member.id)
        embed = make_embed(
            guild, "TRYOUT RESULTS", color=Color.PINK, title=tx(lang, "🎉  ผ่านการคัดเลือก!", "🎉  Tryout passed!"),
            description=tx(
                lang,
                f"ยินดีต้อนรับ {member.mention} สู่ **Main Team** ของ **{club_name(guild)}** 🔥\n"
                "> จากนี้คือนักเตะตัวจริงของทีมแล้ว ลุยกันเต็มที่!",
                f"Welcome {member.mention} to the **{club_name(guild)}** **Main Team** 🔥\n"
                "> You're now a first-team player — give it everything!"),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name=tx(lang, "🎮  ชื่อในเกม", "🎮  In-game name"),
                        value=roster["ign"] or member.display_name, inline=True)
        embed.add_field(name=tx(lang, "📍  ตำแหน่ง", "📍  Position"), value=roster["position"] or "—", inline=True)
        embed.add_field(name=tx(lang, "👕  เบอร์เสื้อ", "👕  Shirt number"),
                        value=f"#{roster['number']}" if roster["number"] else "—", inline=True)
        embed.add_field(name=tx(lang, "🧑‍💼  ผู้คัดเลือก", "🧑‍💼  Reviewed by"), value=interaction.user.mention, inline=True)
        if note:
            embed.add_field(name=tx(lang, "📝  คอมเมนต์จากสตาฟฟ์", "📝  Staff comment"), value=note, inline=False)
        embed.set_footer(text=tx(lang, f"ทำเนียบนักเตะ  •  สมาชิกคนที่ #{self.db.roster_count(guild.id)}",
                                 f"Squad roster  •  member #{self.db.roster_count(guild.id)}"))

        channel = find_channel(guild, "tryout_results")
        if not can_send(channel, guild.me):
            channel = interaction.channel
        file = None
        try:  # การ์ดนักเตะใบแรก (ถ้ามี Pillow) / first player card, if Pillow is installed
            from utils.cardbuild import build_card_file
            file = await build_card_file(self.db, guild, member, lang)
            if file:
                embed.set_image(url="attachment://card.png")
        except Exception:
            log.exception("could not build the player card")
        msg = await channel.send(content=member.mention, embed=embed, **({"file": file} if file else {}))
        await log_event(guild, make_embed(
            guild, "STAFF LOG", color=Color.WIN, title="✅ Tryout passed",
            description=f"{member.mention} → Main Team · by {interaction.user.mention}\n{msg.jump_url}"))

        try:
            dm = make_embed(
                guild, "TRYOUT RESULTS", color=Color.PINK,
                title=tx(lang, "🎉  ยินดีด้วย! คุณผ่านการคัดตัวแล้ว", "🎉  Congratulations! You passed the tryout"),
                description=tx(lang, f"ตอนนี้คุณเป็นนักเตะ **Main Team** ของ **{club_name(guild)}** แล้ว\n{msg.jump_url}",
                               f"You're now a **Main Team** player at **{club_name(guild)}**.\n{msg.jump_url}"))
            await member.send(embed=dm)
        except discord.HTTPException:
            pass
        return msg.jump_url

    # ── ไม่ผ่าน / Fail ──
    async def do_fail(self, interaction: discord.Interaction, member: discord.Member, *, lang: str = "th",
                      reason: str | None, announce: bool) -> None:
        guild = interaction.guild
        trial_role = find_role(guild, "trialist")
        if trial_role and trial_role in member.roles:
            try:
                await member.remove_roles(trial_role, reason=tx(lang, f"ไม่ผ่านคัดตัว ({interaction.user})",
                                                                 f"Failed tryout ({interaction.user})"))
            except discord.Forbidden:
                raise TryoutError(tx(lang, "บอทถอดยศ Trialists ไม่ได้ — เช็กลำดับยศของบอท",
                                     "The bot can't remove the Trialists role — check the bot's role order."))

        app = self.db.latest_application(guild.id, member.id)
        if app and app["status"] == "pending":
            self.db.set_application_status(app["id"], "failed", interaction.user.id, reason)
            await self._update_app_message(guild, app["id"], member, note=tx(
                lang, f"❌ {member.mention} **ไม่ผ่านรอบนี้** (โดย {interaction.user.mention}) — กด 🔒 ปิดห้องเมื่อเสร็จ",
                f"❌ {member.mention} **did not pass** (by {interaction.user.mention}) — press 🔒 Close room when done"))
        await log_event(guild, make_embed(
            guild, "STAFF LOG", color=Color.LOSS, title="❌ Tryout not passed",
            description=f"{member.mention} · by {interaction.user.mention}" + (f"\n> {trunc(reason, 200)}" if reason else "")))

        title = tx(lang, "📋  ผลการคัดตัว", "📋  Tryout result")
        text = tx(
            lang,
            f"ขอบคุณ {member.mention} ที่มาคัดตัวกับ **{club_name(guild)}** นะ\n"
            "> รอบนี้ยังไม่ผ่าน แต่เราเปิดรับสมัครใหม่เสมอ ฝึกต่อแล้วกลับมาลุยกันอีกครั้ง 💪",
            f"Thanks {member.mention} for trying out with **{club_name(guild)}**.\n"
            "> You didn't make it this round, but applications are always open — keep practising and come back! 💪")
        if announce:
            channel = find_channel(guild, "tryout_results")
            if can_send(channel, guild.me):
                await channel.send(embed=make_embed(guild, "TRYOUT RESULTS", title=title,
                                                    description=text, color=Color.MUTED))
        try:
            dm = make_embed(guild, "TRYOUT RESULTS", title=title, description=text, color=Color.MUTED)
            if reason:
                dm.add_field(name=tx(lang, "💬  คำแนะนำจากสตาฟฟ์", "💬  Feedback from staff"), value=reason, inline=False)
            await member.send(embed=dm)
        except discord.HTTPException:
            pass

    # ═════════════ คำสั่ง / Commands ═════════════
    async def _post_panel(self, interaction: discord.Interaction, language) -> None:
        lang = resolve(self.db, interaction, language)  # ป้ายนี้และฟอร์มสมัครจะใช้ภาษานี้
        guild = interaction.guild
        embed = make_embed(
            guild, "TRYOUTS", color=Color.PURPLE,
            title=tx(lang, "🏅  เปิดรับสมัครคัดตัวนักเตะ", "🏅  Player tryouts are open"),
            description=tx(
                lang,
                f"อยากเป็นส่วนหนึ่งของ **{club_name(guild)}** ไหม? กดปุ่มด้านล่างเพื่อกรอกใบสมัครได้เลย!\n\n"
                "**ขั้นตอน**\n"
                "`1` กด **📝 สมัครคัดตัว** แล้วกรอกฟอร์ม\n"
                "`2` บอทเปิด **ห้องส่วนตัว** ให้คุณคุยกับสตาฟฟ์ (คนอื่นมองไม่เห็น) + ให้ยศ **Trialists**\n"
                f"`3` สตาฟฟ์นัดทดสอบฝีเท้า แล้วประกาศผลที่ {_ch_mention(guild, 'tryout_results', 'tryout-results')}\n"
                "`4` ผ่านแล้วได้ยศ **Main Team Players** + ชื่อขึ้นทำเนียบนักเตะ 🎉",
                f"Want to be part of **{club_name(guild)}**? Press the button below to fill in your application!\n\n"
                "**How it works**\n"
                "`1` Press **📝 Apply for tryouts** and fill in the form\n"
                "`2` The bot opens a **private room** for you and staff (nobody else can see it) + gives you **Trialists**\n"
                f"`3` Staff arrange your trial and post results in {_ch_mention(guild, 'tryout_results', 'tryout-results')}\n"
                "`4` Pass and you get **Main Team Players** + a spot on the squad roster 🎉"),
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.set_footer(text=tx(lang, "ข้อมูลที่กรอกเห็นเฉพาะสตาฟฟ์ — ไม่ถูกโพสต์สาธารณะ",
                                 "What you fill in is visible to staff only — it's never posted publicly"))
        view = discord.ui.View(timeout=None)
        view.add_item(ApplyButton(lang))
        msg = await interaction.channel.send(embed=embed, view=view)
        try:
            await msg.pin()   # ปักหมุด / pin it
            pinned = tx(lang, " และปักหมุดแล้ว", " and pinned it")
        except discord.HTTPException:
            pinned = tx(lang, " (ปักหมุดไม่ได้ — ต้องมีสิทธิ์ Manage Messages)", " (couldn't pin — needs Manage Messages)")
        await send(interaction, embed=ok(tx(lang, f"โพสต์ป้ายรับสมัครแล้ว{pinned}", f"Tryout panel posted{pinned}.")))

    @app_commands.command(
        name="setup-tryout",
        description=bi("Post the tryout panel (Apply button → private ticket room)",
                       "โพสต์ป้ายรับสมัครคัดตัว (ปุ่มสมัคร → ห้องส่วนตัว)"))
    @lang_option
    @staff_only()
    async def setup_tryout(self, interaction: discord.Interaction,
                           language: Optional[app_commands.Choice[str]] = None):
        await self._post_panel(interaction, language)

    @app_commands.command(
        name="tryout-panel",
        description=bi("Same as /setup-tryout", "เหมือน /setup-tryout"))
    @lang_option
    @staff_only()
    async def tryout_panel(self, interaction: discord.Interaction,
                           language: Optional[app_commands.Choice[str]] = None):
        await self._post_panel(interaction, language)

    @app_commands.command(
        name="tryout-pass",
        description=bi("Pass a tryout (Trialists → Main Team)", "ประกาศผ่านคัดตัว (Trialists → Main Team)"))
    @app_commands.describe(member=bi("Player who passed", "ผู้ที่ผ่านการคัดตัว"),
                           position=bi("Position (blank = from application)", "ตำแหน่ง (ไม่ใส่ = ใช้จากใบสมัคร)"),
                           number=bi("Shirt number", "เบอร์เสื้อ"),
                           note=bi("Staff comment", "คอมเมนต์จากสตาฟฟ์"))
    @lang_option
    @staff_only()
    async def tryout_pass(self, interaction: discord.Interaction, member: discord.Member,
                          position: str | None = None, number: Optional[app_commands.Range[int, 1, 99]] = None,
                          note: str | None = None, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            url = await self.do_pass(interaction, member, lang=lang, position=position, number=number, note=note)
        except TryoutError as e:
            return await send(interaction, embed=err(str(e)))
        await send(interaction, embed=ok(tx(lang, f"{member.mention} ผ่านการคัดเลือกแล้ว → {url}",
                                            f"{member.mention} passed the tryout → {url}")))

    @app_commands.command(
        name="tryout-fail",
        description=bi("Record a failed tryout (remove Trialists + DM)", "แจ้งผลไม่ผ่านคัดตัว (ถอดยศ Trialists + DM)"))
    @app_commands.describe(member=bi("Applicant", "ผู้สมัคร"),
                           reason=bi("Reason / feedback (sent by DM)", "เหตุผล/คำแนะนำ (ส่งทาง DM)"),
                           announce=bi("Announce in tryout-results? (default: no)", "ประกาศใน tryout-results ไหม (ค่าเริ่มต้น: ไม่)"))
    @lang_option
    @staff_only()
    async def tryout_fail(self, interaction: discord.Interaction, member: discord.Member,
                          reason: str | None = None, announce: bool = False,
                          language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await self.do_fail(interaction, member, lang=lang, reason=reason, announce=announce)
        except TryoutError as e:
            return await send(interaction, embed=err(str(e)))
        await send(interaction, embed=ok(tx(lang, f"บันทึกผลไม่ผ่านของ {member.mention} แล้ว",
                                            f"Recorded {member.mention} as not passed.")))


async def setup(bot):
    await bot.add_cog(Tryouts(bot))
