"""
🔒 ห้องคุยส่วนตัว — /room-create  (Private rooms: create a room, add / remove people, close it)
สร้างห้องที่เห็นเฉพาะเจ้าของห้อง + คนที่เพิ่มเข้ามา (+ สตาฟฟ์) · ปุ่มในห้อง: เพิ่มคน / เอาคนออก / ปิดห้อง
Creates a private text channel visible only to the owner, the people they add (and staff).
Buttons inside the room: add people, remove people, close room — they survive bot restarts.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.guild import (find_category, find_role, is_staff, lang_option, send, slugify, staff_roles)
from utils.i18n import bi, norm, resolve, tx
from utils.theme import Color, err, make_embed, ok

log = logging.getLogger("clubbot.rooms")

MAX_ROOMS_PER_USER = 3        # สตาฟฟ์ไม่จำกัด / staff are unlimited
TALK = dict(view_channel=True, send_messages=True, read_message_history=True, attach_files=True,
            embed_links=True, add_reactions=True)


def room_embed(guild: discord.Guild, owner: discord.abc.User, lang: str) -> discord.Embed:
    embed = make_embed(
        guild, "PRIVATE ROOM", color=Color.PURPLE,
        title=tx(lang, "🔒  ห้องคุยส่วนตัว", "🔒  Private room"),
        description=tx(
            lang,
            f"ห้องของ {owner.mention} — เห็นเฉพาะคนที่ถูกเพิ่มเข้ามาและสตาฟฟ์\n\n"
            "➕ **เพิ่มคน** เลือกคนที่จะให้เข้าห้องนี้\n➖ **เอาคนออก** ถอนสิทธิ์คนที่เพิ่มไว้\n🗑️ **ปิดห้อง** ลบห้องนี้ถาวร",
            f"{owner.mention}'s room — only people added here and staff can see it.\n\n"
            "➕ **Add people** pick who can join this room\n➖ **Remove people** take their access away\n"
            "🗑️ **Close room** deletes this room for good"))
    embed.set_footer(text=tx(lang, "เฉพาะเจ้าของห้องและสตาฟฟ์ใช้ปุ่มได้", "Only the owner and staff can use the buttons"))
    return embed


def room_view(lang: str) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(RoomButton("add", tx(lang, "เพิ่มคน", "Add people"), "➕", discord.ButtonStyle.success))
    view.add_item(RoomButton("remove", tx(lang, "เอาคนออก", "Remove people"), "➖", discord.ButtonStyle.secondary))
    view.add_item(RoomButton("close", tx(lang, "ปิดห้อง", "Close room"), "🗑️", discord.ButtonStyle.danger))
    return view


class RoomButton(discord.ui.DynamicItem[discord.ui.Button], template=r"room:(?P<act>add|remove|close)"):
    def __init__(self, act: str, label: str | None = None, emoji: str | None = None,
                 style: discord.ButtonStyle = discord.ButtonStyle.secondary):
        super().__init__(discord.ui.Button(label=label, emoji=emoji, style=style, custom_id=f"room:{act}"))
        self.act = act

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(match["act"])

    async def callback(self, interaction: discord.Interaction):
        await interaction.client.get_cog("Rooms").handle_button(interaction, self.act)


class PersonPicker(discord.ui.View):
    """เมนูเลือกคน (เห็นเฉพาะคนกด) / ephemeral picker for adding or removing people"""

    def __init__(self, cog: "Rooms", channel: discord.TextChannel, owner_id: int, mode: str, lang: str):
        super().__init__(timeout=120)
        self.cog, self.channel, self.owner_id, self.mode, self.lang = cog, channel, owner_id, mode, lang
        self.select = discord.ui.UserSelect(
            placeholder=tx(lang, "เลือกคน (เลือกได้หลายคน)…", "Select people…"), min_values=1, max_values=10)
        self.select.callback = self.on_select
        self.add_item(self.select)

    async def on_select(self, interaction: discord.Interaction) -> None:
        if not (is_staff(interaction.user) or interaction.user.id == self.owner_id):
            return await send(interaction, embed=err(tx(self.lang, "เฉพาะเจ้าของห้องหรือสตาฟฟ์", "Owner or staff only.")))
        people = [m for m in self.select.values if not m.bot and m.id != self.owner_id]
        if not people:
            return await interaction.response.edit_message(
                content=tx(self.lang, "⚠️ เลือกบอทหรือเจ้าของห้องไม่ได้", "⚠️ You can't pick bots or the owner."), view=None)
        done = []
        for m in people:
            try:
                if self.mode == "add":
                    await self.channel.set_permissions(m, overwrite=discord.PermissionOverwrite(**TALK),
                                                       reason=f"Private room: added by {interaction.user}")
                else:
                    await self.channel.set_permissions(m, overwrite=None,
                                                       reason=f"Private room: removed by {interaction.user}")
                done.append(m)
            except discord.Forbidden:
                return await interaction.response.edit_message(
                    content=tx(self.lang, "⚠️ บอทแก้สิทธิ์ห้องไม่ได้ — ต้องมี Manage Channels / Manage Roles",
                               "⚠️ The bot can't edit this room — it needs Manage Channels / Manage Roles."), view=None)
            except discord.HTTPException:
                continue
        mentions = " ".join(m.mention for m in done) or "—"
        await interaction.response.edit_message(
            content=(tx(self.lang, f"✅ เพิ่ม {mentions} แล้ว", f"✅ Added {mentions}") if self.mode == "add"
                     else tx(self.lang, f"✅ เอา {mentions} ออกแล้ว", f"✅ Removed {mentions}")),
            view=None, allowed_mentions=discord.AllowedMentions.none())
        self.stop()
        if self.mode == "add" and done:
            await self.channel.send(
                tx(self.lang, f"👋 {' '.join(m.mention for m in done)} ถูกเพิ่มเข้าห้องโดย {interaction.user.mention}",
                   f"👋 {' '.join(m.mention for m in done)} added by {interaction.user.mention}"),
                allowed_mentions=discord.AllowedMentions(users=True))


class ConfirmClose(discord.ui.View):
    def __init__(self, cog: "Rooms", channel: discord.TextChannel, lang: str):
        super().__init__(timeout=60)
        self.cog, self.channel, self.lang = cog, channel, lang
        btn = discord.ui.Button(label=tx(lang, "ยืนยันปิดห้อง", "Yes, close it"), emoji="🗑️", style=discord.ButtonStyle.danger)
        btn.callback = self.confirm
        self.add_item(btn)

    async def confirm(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(content=tx(self.lang, "กำลังปิดห้อง…", "Closing the room…"), view=None)
        self.cog.db.delete_room(self.channel.id)
        try:
            await self.channel.delete(reason=f"Private room closed by {interaction.user}")
        except discord.HTTPException:
            log.warning("could not delete room %s", self.channel.id)
        self.stop()


class RoomsDB:
    """ตารางห้องส่วนตัว อยู่ในไฟล์นี้ไฟล์เดียว (ไม่ต้องแก้ database.py) / self-contained, no database.py change needed"""

    def __init__(self, db):
        self.db = db
        db._exec("CREATE TABLE IF NOT EXISTS private_rooms (channel_id INTEGER PRIMARY KEY, guild_id INTEGER NOT NULL,"
                 " owner_id INTEGER NOT NULL, lang TEXT DEFAULT 'th', created_at INTEGER NOT NULL)")

    def add_room(self, channel_id, guild_id, owner_id, lang="th"):
        self.db._exec("INSERT OR REPLACE INTO private_rooms (channel_id, guild_id, owner_id, lang, created_at)"
                      " VALUES (?, ?, ?, ?, ?)", (channel_id, guild_id, owner_id, lang, int(time.time())))

    def get_room(self, channel_id):
        return self.db._one("SELECT * FROM private_rooms WHERE channel_id = ?", (channel_id,))

    def rooms_of(self, guild_id, owner_id):
        return self.db._all("SELECT * FROM private_rooms WHERE guild_id = ? AND owner_id = ?", (guild_id, owner_id))

    def delete_room(self, channel_id):
        self.db._exec("DELETE FROM private_rooms WHERE channel_id = ?", (channel_id,))

    def __getattr__(self, name):              # ที่เหลือ (ภาษา ฯลฯ) ส่งต่อให้ฐานข้อมูลหลัก
        return getattr(self.db, name)


class Rooms(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = RoomsDB(bot.db)

    async def cog_load(self):
        self.bot.add_dynamic_items(RoomButton)

    async def cog_unload(self):
        self.bot.remove_dynamic_items(RoomButton)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        if self.db.get_room(channel.id):
            self.db.delete_room(channel.id)

    # ═════════════ /room-create ═════════════
    @app_commands.command(
        name="room-create",
        description=bi("Create a private room and add people to it", "สร้างห้องคุยส่วนตัว และเพิ่มคนเข้าห้อง"))
    @app_commands.describe(
        name=bi("Room name, e.g. tactics-talk", "ชื่อห้อง เช่น tactics-talk"),
        member1=bi("Add someone (optional)", "เพิ่มคน (ไม่บังคับ)"),
        member2=bi("Add someone (optional)", "เพิ่มคน (ไม่บังคับ)"),
        member3=bi("Add someone (optional)", "เพิ่มคน (ไม่บังคับ)"))
    @lang_option
    async def room_create(self, interaction: discord.Interaction, name: app_commands.Range[str, 1, 40],
                          member1: discord.Member | None = None, member2: discord.Member | None = None,
                          member3: discord.Member | None = None,
                          language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        guild, owner = interaction.guild, interaction.user
        main_role = find_role(guild, "main_team")
        if not is_staff(owner):
            if main_role and main_role not in owner.roles:
                return await send(interaction, embed=err(tx(
                    lang, "ห้องส่วนตัวสร้างได้เฉพาะนักเตะ **Main Team** และสตาฟฟ์",
                    "Private rooms are for **Main Team** players and staff.")))
            if len(self.db.rooms_of(guild.id, owner.id)) >= MAX_ROOMS_PER_USER:
                return await send(interaction, embed=err(tx(
                    lang, f"คุณมีห้องส่วนตัวครบ {MAX_ROOMS_PER_USER} ห้องแล้ว ปิดห้องเก่าก่อนนะ",
                    f"You already have {MAX_ROOMS_PER_USER} private rooms — close one first.")))

        await interaction.response.defer(ephemeral=True, thinking=True)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            owner: discord.PermissionOverwrite(**TALK),
            guild.me: discord.PermissionOverwrite(**TALK, manage_channels=True, manage_messages=True,
                                                  manage_permissions=True),
        }
        for role in staff_roles(guild)[:80]:
            overwrites[role] = discord.PermissionOverwrite(**TALK)
        invited = [m for m in {m.id: m for m in (member1, member2, member3) if m and not m.bot}.values()
                   if m.id != owner.id]
        for m in invited:
            overwrites[m] = discord.PermissionOverwrite(**TALK)
        try:
            channel = await guild.create_text_channel(
                name=f"room-{slugify(name, 'private')}", category=find_category(guild), overwrites=overwrites,
                topic=f"Private room · owner {owner} ({owner.id})", reason=f"Private room by {owner}")
        except discord.Forbidden:
            return await send(interaction, embed=err(tx(
                lang, "บอทสร้างห้องไม่ได้ — ต้องมีสิทธิ์ **Manage Channels**",
                "The bot can't create the room — it needs **Manage Channels**.")))
        except discord.HTTPException:
            return await send(interaction, embed=err(tx(
                lang, "สร้างห้องไม่สำเร็จ (หมวดอาจเต็ม) ลองใหม่อีกครั้ง",
                "Couldn't create the room (the category may be full). Try again.")))

        self.db.add_room(channel.id, guild.id, owner.id, lang)
        mentions = " ".join([owner.mention, *(m.mention for m in invited)])
        msg = await channel.send(content=mentions, embed=room_embed(guild, owner, lang), view=room_view(lang),
                                 allowed_mentions=discord.AllowedMentions(users=True))
        try:
            await msg.pin()
        except discord.HTTPException:
            pass
        await send(interaction, embed=ok(tx(lang, f"สร้างห้อง {channel.mention} แล้ว", f"Created {channel.mention}")))

    # ═════════════ ปุ่มในห้อง / In-room buttons ═════════════
    async def handle_button(self, interaction: discord.Interaction, act: str) -> None:
        channel = interaction.channel
        room = self.db.get_room(channel.id) if channel else None
        lang = resolve(self.db, interaction)
        if not room:
            return await send(interaction, embed=err(tx(lang, "ห้องนี้ไม่ได้อยู่ในระบบห้องส่วนตัวแล้ว",
                                                        "This room is no longer tracked.")))
        lang = norm(room["lang"])
        if not (is_staff(interaction.user) or interaction.user.id == room["owner_id"]):
            return await send(interaction, embed=err(tx(lang, "เฉพาะเจ้าของห้องหรือสตาฟฟ์เท่านั้น",
                                                        "Only the room owner or staff can do that.")))
        if act == "close":
            return await send(interaction, content=tx(lang, "ปิดห้องนี้ถาวรเลยไหม? ข้อความทั้งหมดจะหายไป",
                                                      "Close this room for good? All messages will be lost."),
                              view=ConfirmClose(self, channel, lang))
        prompt = (tx(lang, "➕ เลือกคนที่จะเพิ่มเข้าห้อง", "➕ Pick who to add to this room") if act == "add"
                  else tx(lang, "➖ เลือกคนที่จะเอาออกจากห้อง", "➖ Pick who to remove from this room"))
        await send(interaction, content=prompt, view=PersonPicker(self, channel, room["owner_id"], act, lang))


async def setup(bot):
    await bot.add_cog(Rooms(bot))
