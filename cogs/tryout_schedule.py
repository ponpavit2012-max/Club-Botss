"""
📅 ตารางทดสอบฝีเท้า (Tryout Schedule) — /tryout-slot-add /tryout-schedule /tryout-slot-delete

สตาฟฟ์เปิดช่วงเวลา → ผู้สมัครกดปุ่ม "เลือกเวลาทดสอบ" ในห้อง ticket ของตัวเอง แล้วเลือกจากรายการ
→ สตาฟฟ์กด ✅ รับได้ / ❌ ไม่ได้ ในห้องเดียวกัน · รับแล้วบอทตั้งนัด + เตือนก่อนเริ่มให้เอง
"""
from __future__ import annotations

import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils.guild import is_staff, lang_option, log_event, send, staff_only
from utils.i18n import bi, norm, resolve, tx
from utils.parsing import TimeParseError, parse_time
from utils.theme import Color, err, make_embed, ok, trunc, ts

ICON = {"requested": "🟡", "approved": "🟢", "declined": "🔴", "cancelled": "⚫"}


class SlotPickButton(discord.ui.DynamicItem[discord.ui.Button], template=r"tryslot:pick:(?P<aid>\d+)"):
    def __init__(self, app_id: int, lang: str = "th"):
        super().__init__(discord.ui.Button(label=tx(lang, "เลือกเวลาทดสอบ", "Pick a trial time"), emoji="🗓️",
                                           style=discord.ButtonStyle.primary, custom_id=f"tryslot:pick:{app_id}"))
        self.app_id = app_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(int(match["aid"]))

    async def callback(self, interaction: discord.Interaction):
        await interaction.client.get_cog("TryoutSchedule").open_picker(interaction, self.app_id)


class SlotDecideButton(discord.ui.DynamicItem[discord.ui.Button],
                       template=r"tryslot:(?P<act>ok|no):(?P<sid>\d+):(?P<aid>\d+)"):
    def __init__(self, act: str, sid: int, app_id: int, lang: str = "th"):
        yes = act == "ok"
        super().__init__(discord.ui.Button(
            label=tx(lang, "รับได้", "Accept") if yes else tx(lang, "ไม่ได้ (ให้เลือกใหม่)", "Can't (pick again)"),
            emoji="✅" if yes else "❌",
            style=discord.ButtonStyle.success if yes else discord.ButtonStyle.danger,
            custom_id=f"tryslot:{act}:{sid}:{app_id}"))
        self.act, self.sid, self.app_id = act, sid, app_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(match["act"], int(match["sid"]), int(match["aid"]))

    async def callback(self, interaction: discord.Interaction):
        await interaction.client.get_cog("TryoutSchedule").decide(interaction, self.act, self.sid, self.app_id)


class SlotSelect(discord.ui.Select):
    def __init__(self, cog: "TryoutSchedule", app_id: int, slots, lang: str):
        opts = [discord.SelectOption(
            label=time.strftime("%a %d/%m %H:%M", time.gmtime(sl["start_ts"] + config.TZ.utcoffset(None).total_seconds())),
            value=str(sl["id"]), description=trunc(sl["note"] or tx(lang, "ว่าง", "Open"), 100)) for sl in slots[:25]]
        super().__init__(placeholder=tx(lang, "เลือกช่วงเวลาที่สะดวก", "Choose a time that suits you"), options=opts)
        self.cog, self.app_id, self.lang = cog, app_id, lang

    async def callback(self, interaction: discord.Interaction):
        await self.cog.request(interaction, self.app_id, int(self.values[0]), self.lang)


class TryoutSchedule(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.bot.add_dynamic_items(SlotPickButton, SlotDecideButton)

    async def cog_unload(self):
        self.bot.remove_dynamic_items(SlotPickButton, SlotDecideButton)

    # ── ผู้สมัครเลือกเวลา ──
    async def open_picker(self, interaction: discord.Interaction, app_id: int):
        app = self.db.get_application(app_id)
        lang = norm(app["lang"]) if app else resolve(self.db, interaction)
        if not app or app["status"] != "pending":
            return await send(interaction, embed=err(tx(lang, "ใบสมัครนี้ตัดสินผลแล้ว", "This application is already decided.")))
        if interaction.user.id != app["user_id"]:
            return await send(interaction, embed=err(tx(lang, "ปุ่มนี้สำหรับเจ้าของใบสมัคร (สตาฟฟ์ใช้ 📅 นัดทดสอบ)",
                                                         "This button is for the applicant (staff use 📅 Set trial).")))
        slots = self.db.open_slots(interaction.guild_id, int(time.time()), app_id)
        if not slots:
            return await send(interaction, embed=err(tx(
                lang, "ตอนนี้ยังไม่มีช่วงเวลาว่าง — รอสตาฟฟ์เปิดเพิ่มนะ", "No open times right now — staff will add more soon.")))
        view = discord.ui.View(timeout=180)
        view.add_item(SlotSelect(self, app_id, slots, lang))
        await send(interaction, content=tx(lang, "🗓️ เลือกเวลาที่สะดวก (เวลาไทย) — สตาฟฟ์จะยืนยันให้อีกที",
                                           "🗓️ Pick a time (server timezone) — staff will confirm it"), view=view)

    async def request(self, interaction: discord.Interaction, app_id: int, sid: int, lang: str):
        app, slot = self.db.get_application(app_id), self.db.get_slot(sid)
        if not app or app["status"] != "pending" or interaction.user.id != app["user_id"]:
            return await send(interaction, embed=err(tx(lang, "ทำรายการนี้ไม่ได้", "You can't do that.")))
        if not slot or slot["start_ts"] < time.time() or self.db.slot_taken(sid) >= slot["capacity"]:
            return await send(interaction, embed=err(tx(lang, "ช่วงเวลานี้เต็มหรือหมดอายุแล้ว เลือกใหม่นะ",
                                                         "That time is full or has passed — pick another.")))
        prev = self.db.active_booking(app_id)
        if prev and prev["status"] == "approved":                 # เปลี่ยนเวลา → ล้างนัดเดิมจนกว่าสตาฟฟ์จะยืนยันใหม่
            self.db._exec("UPDATE applications SET trial_ts = NULL WHERE id = ?", (app_id,))
        self.db.book_slot(sid, app_id, app["user_id"])
        await interaction.response.edit_message(content=tx(lang, "ส่งคำขอแล้ว ✅ รอสตาฟฟ์ยืนยัน", "Request sent ✅ waiting for staff"),
                                                view=None)
        embed = make_embed(
            interaction.guild, "TRYOUTS", color=Color.GOLD, title=tx(lang, "🗓️  ขอนัดเวลาทดสอบ", "🗓️  Trial time request"),
            description=f"<@{app['user_id']}>\n🕘 {ts(slot['start_ts'], 'F')}  ({ts(slot['start_ts'], 'R')})"
                        + (f"\n> {trunc(slot['note'], 150)}" if slot["note"] else ""))
        embed.set_footer(text=tx(lang, "สตาฟฟ์: กดรับได้ หรือ ไม่ได้", "Staff: accept or decline"))
        view = discord.ui.View(timeout=None)
        view.add_item(SlotDecideButton("ok", sid, app_id, lang))
        view.add_item(SlotDecideButton("no", sid, app_id, lang))
        await interaction.channel.send(embed=embed, view=view)

    # ── สตาฟฟ์ตัดสิน ──
    async def decide(self, interaction: discord.Interaction, act: str, sid: int, app_id: int):
        lang = resolve(self.db, interaction)
        if not is_staff(interaction.user):
            return await send(interaction, embed=err(tx(lang, "เฉพาะสตาฟฟ์", "Staff only.")))
        app, slot, bk = self.db.get_application(app_id), self.db.get_slot(sid), self.db.get_booking(sid, app_id)
        if not (app and slot and bk) or bk["status"] != "requested":
            return await send(interaction, embed=err(tx(lang, "คำขอนี้ถูกจัดการไปแล้วหรือถูกยกเลิก",
                                                         "This request was already handled or cancelled.")))
        alang = norm(app["lang"])
        yes = act == "ok"
        if yes and self.db._one("SELECT COUNT(*) AS n FROM tryout_bookings WHERE slot_id = ? AND status = 'approved'",
                                (sid,))["n"] >= slot["capacity"]:
            return await send(interaction, embed=err(tx(lang, "ช่วงนี้รับครบแล้ว", "That slot is already full.")))
        self.db.set_booking_status(sid, app_id, "approved" if yes else "declined")
        if yes:
            self.db.set_trial(app_id, slot["start_ts"])
        desc = (tx(alang, f"✅ ยืนยันนัดทดสอบ\n🕘 {ts(slot['start_ts'], 'F')} ({ts(slot['start_ts'], 'R')})\nบอทจะเตือนก่อนเริ่ม",
                   f"✅ Trial confirmed\n🕘 {ts(slot['start_ts'], 'F')} ({ts(slot['start_ts'], 'R')})\nThe bot will remind you")
                if yes else
                tx(alang, "❌ เวลานี้สตาฟฟ์ไม่สะดวก — กด 🗓️ เลือกเวลาทดสอบ ใหม่ได้เลย",
                   "❌ Staff can't do that time — press 🗓️ Pick a trial time to choose another."))
        embed = make_embed(interaction.guild, "TRYOUTS", color=Color.WIN if yes else Color.LOSS,
                           title=tx(alang, "🗓️  ผลการนัดเวลา", "🗓️  Trial time result"), description=desc)
        embed.set_footer(text=f"{interaction.user.display_name}")
        await interaction.response.edit_message(view=None)
        await interaction.channel.send(content=f"<@{app['user_id']}>", embed=embed)
        tryouts = self.bot.get_cog("Tryouts")
        if tryouts:
            await tryouts._update_app_message(interaction.guild, app_id, interaction.guild.get_member(app["user_id"]))
        await log_event(interaction.guild, make_embed(
            interaction.guild, "STAFF LOG", color=Color.PURPLE,
            title=f"🗓️ Trial slot {'approved' if yes else 'declined'} · app #{app_id}",
            description=f"<@{app['user_id']}> · {ts(slot['start_ts'], 'F')} · by {interaction.user.mention}"))

    # ── คำสั่งสตาฟฟ์ ──
    @app_commands.command(name="tryout-slot-add", description=bi("Open a tryout time slot applicants can pick",
                                                                 "เปิดช่วงเวลาทดสอบให้ผู้สมัครเลือก"))
    @app_commands.describe(time=bi("e.g. 21:00, tomorrow 20:30, 25/12 21:00", "เช่น 21:00, พรุ่งนี้ 20:30, 25/12 21:00"),
                           capacity=bi("How many applicants fit (default 1)", "รับได้กี่คน (ค่าเริ่มต้น 1)"),
                           note=bi("Details, e.g. voice room (optional)", "รายละเอียด เช่น ห้องเสียง (ไม่บังคับ)"))
    @lang_option
    @staff_only()
    async def slot_add(self, interaction: discord.Interaction, time: str,
                       capacity: app_commands.Range[int, 1, 20] = 1, note: str | None = None,
                       language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        try:
            when = parse_time(time, config.TZ, lang=lang)
        except TimeParseError as e:
            return await send(interaction, embed=err(str(e)))
        sid = self.db.add_slot(interaction.guild_id, int(when.timestamp()), capacity, trunc(note, 100) if note else None,
                               interaction.user.id)
        await send(interaction, embed=ok(tx(lang, f"เปิดช่วง `#{sid}` {ts(when, 'F')} (รับ {capacity} คน)",
                                            f"Slot `#{sid}` opened {ts(when, 'F')} (fits {capacity})")))

    @app_commands.command(name="tryout-schedule", description=bi("See tryout slots and who booked them",
                                                                 "ดูตารางทดสอบและใครจองช่วงไหน"))
    @lang_option
    @staff_only()
    async def schedule_view(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        slots = self.db.slots(interaction.guild_id, int(time.time()) - 3600)
        if not slots:
            return await send(interaction, embed=err(tx(lang, "ยังไม่มีช่วงเวลา — เปิดด้วย /tryout-slot-add",
                                                         "No slots yet — open one with /tryout-slot-add")))
        embed = make_embed(interaction.guild, "TRYOUT SCHEDULE", color=Color.PURPLE,
                           title=tx(lang, "🗓️  ตารางทดสอบฝีเท้า", "🗓️  Tryout schedule"),
                           description=tx(lang, "🟡 รอยืนยัน · 🟢 รับแล้ว · 🔴 ปฏิเสธ", "🟡 pending · 🟢 accepted · 🔴 declined"))
        for sl in slots[:24]:
            bks = [b for b in self.db.slot_bookings(sl["id"]) if b["status"] != "cancelled"]
            body = "\n".join(f"{ICON[b['status']]} <@{b['user_id']}> · app #{b['app_id']}" for b in bks) or \
                tx(lang, "_ยังว่าง_", "_open_")
            embed.add_field(name=f"#{sl['id']} · {ts(sl['start_ts'], 'f')} · {self.db.slot_taken(sl['id'])}/{sl['capacity']}",
                            value=body, inline=False)
        await send(interaction, embed=embed)

    @app_commands.command(name="tryout-slot-delete", description=bi("Delete a tryout slot", "ลบช่วงเวลาทดสอบ"))
    @app_commands.describe(slot=bi("Pick the slot", "เลือกช่วงเวลา"))
    @lang_option
    @staff_only()
    async def slot_delete(self, interaction: discord.Interaction, slot: int,
                          language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        done = self.db.delete_slot(interaction.guild_id, slot)
        await send(interaction, embed=(ok if done else err)(
            tx(lang, f"ลบช่วง #{slot} แล้ว" if done else f"ไม่พบช่วง #{slot}",
               f"Deleted slot #{slot}" if done else f"Slot #{slot} not found")))

    @slot_delete.autocomplete("slot")
    async def _slot_ac(self, interaction: discord.Interaction, current: str):
        return [app_commands.Choice(name=f"#{s['id']} · {time.strftime('%d/%m %H:%M', time.gmtime(s['start_ts'] + int(config.TZ.utcoffset(None).total_seconds())))}",
                                    value=s["id"]) for s in self.db.slots(interaction.guild_id, 0)][:25]


async def setup(bot):
    await bot.add_cog(TryoutSchedule(bot))
