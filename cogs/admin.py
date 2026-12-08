"""
🧰 เครื่องมือแอดมิน — /setup-server /role-panel /backup  (Admin tools, Thai / English)

• /setup-server  สร้างห้อง + ยศ + สิทธิ์ที่บอทต้องใช้ให้ครบในคำสั่งเดียว (ดูตัวอย่างก่อน แล้วค่อย confirm)
• /role-panel    แผงปุ่มให้สมาชิกกดรับ/ถอดยศแจ้งเตือนเอง (Scrim Ping / Match Ping / ตำแหน่ง)
• /backup        ส่งไฟล์ฐานข้อมูลสำรองให้แอดมิน · บอทสำรองอัตโนมัติวันละครั้ง เก็บล่าสุด BACKUP_KEEP ไฟล์
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
from utils.guild import (can_send, find_channel, find_role, guild_lang, lang_option, log_event, send, staff_roles)
from utils.i18n import bi, resolve, tx
from utils.theme import Color, err, make_embed, ok, trunc

log = logging.getLogger("clubbot.admin")

# ═════════════════════ /setup-server ═════════════════════
ROLE_SPECS = {   # key → (สี, mentionable, hoist)
    "trialist":   (0xE67E22, False, False),
    "main_team":  (0xF1C40F, False, True),
    "scrim_ping": (0x3498DB, True, False),
    "match_ping": (0x2ECC71, True, False),
}
STAFF_ROLE_NAME = "Staff"
# (ชื่อหมวด, [(key ห้อง, โหมดสิทธิ์)])   read = ทุกคนอ่านได้ · team = เฉพาะทีมหลัก · staff = เฉพาะสตาฟฟ์
LAYOUT = [
    ("⚽ CLUB", [("main_team", "team"), ("schedule", "read"), ("upcoming", "read"), ("tactics", "read"),
                 ("match_results", "read"), ("scrim_results", "read"), ("scrims", "read")]),
    ("📝 TRYOUTS", [("tryouts", "read"), ("tryout_results", "read")]),
    ("🔒 STAFF", [("staff_log", "staff")]),
]
TICKETS_CATEGORY_NAME = "🎫 tickets"
TOPICS = {  # key → (ไทย, English)
    "main_team":     ("คุยกันในทีมหลัก", "Main team chat"),
    "schedule":      ("ตารางแข่ง — กดปุ่มพร้อมลงสนาม/ไม่ว่าง", "Match schedule — press Ready / Unavailable"),
    "upcoming":      ("บอร์ดแมตช์ถัดไป (บอทอัปเดตเอง)", "Next-match board (auto-updated by the bot)"),
    "tactics":       ("แผนการเล่น + ตัวจริง", "Formations + starting XI"),
    "match_results": ("ผลแข่งทางการ", "Official match results"),
    "scrim_results": ("ผลสกริม / กระชับมิตร", "Scrim & friendly results"),
    "scrims":        ("หาคู่ซ้อม", "Scrim finder"),
    "tryouts":       ("รับสมัครนักเตะ — กดปุ่มสมัคร", "Player tryouts — press Apply"),
    "tryout_results": ("ผลการคัดตัว", "Tryout results"),
    "staff_log":     ("log ของสตาฟฟ์ (ห้องลับ)", "Staff log (private)"),
}
BOT_PERMS = dict(view_channel=True, send_messages=True, embed_links=True, attach_files=True,
                 read_message_history=True, manage_messages=True, mention_everyone=True)


def _has_tickets_category(guild: discord.Guild) -> bool:
    if config.TICKET_CATEGORY_ID and isinstance(guild.get_channel(config.TICKET_CATEGORY_ID), discord.CategoryChannel):
        return True
    return any(config.TICKET_CATEGORY in "".join(c for c in cat.name.lower() if c.isalnum()) for cat in guild.categories)


def make_plan(guild: discord.Guild) -> dict:
    """ดูว่าอะไรขาดบ้าง (ไม่แก้อะไรในเซิร์ฟเวอร์)"""
    return {
        "roles": [k for k in ROLE_SPECS if find_role(guild, k) is None],
        "staff": not staff_roles(guild),
        "channels": [(cat, key, mode) for cat, items in LAYOUT for key, mode in items if find_channel(guild, key) is None],
        "tickets": not _has_tickets_category(guild),
    }


def plan_is_empty(plan: dict) -> bool:
    return not (plan["roles"] or plan["staff"] or plan["channels"] or plan["tickets"])


def channel_overwrites(guild: discord.Guild, mode: str, main_team: discord.Role | None,
                       staff: list[discord.Role]) -> dict:
    ow: dict = {}
    everyone = guild.default_role
    if mode == "read":
        ow[everyone] = discord.PermissionOverwrite(view_channel=True, send_messages=False, add_reactions=True,
                                                   create_public_threads=False, create_private_threads=False)
    else:
        ow[everyone] = discord.PermissionOverwrite(view_channel=False)
        if mode == "team" and main_team:
            ow[main_team] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True,
                                                        attach_files=True, embed_links=True, add_reactions=True)
    for role in staff:
        ow[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True,
                                               manage_messages=True)
    ow[guild.me] = discord.PermissionOverwrite(**BOT_PERMS)
    return ow


def describe_plan(plan: dict, lang: str) -> list[str]:
    lines = []
    if plan["roles"]:
        lines.append(tx(lang, "🎭 ยศที่จะสร้าง: ", "🎭 Roles to create: ")
                     + ", ".join(f"`{config.ROLES[k][0]}`" for k in plan["roles"]))
    if plan["staff"]:
        lines.append(tx(lang, f"🛡️ ยศสตาฟฟ์: `{STAFF_ROLE_NAME}` (ยังไม่มียศสตาฟฟ์เลย)",
                        f"🛡️ Staff role: `{STAFF_ROLE_NAME}` (no staff role found)"))
    if plan["channels"]:
        lines.append(tx(lang, "📺 ห้องที่จะสร้าง:", "📺 Channels to create:"))
        lines += [f"　• `{config.CHANNELS[key][0]}` → {cat}" for cat, key, _ in plan["channels"]]
    if plan["tickets"]:
        lines.append(tx(lang, f"🎫 หมวดห้องใบสมัคร (ซ่อน): `{TICKETS_CATEGORY_NAME}`",
                        f"🎫 Private ticket category: `{TICKETS_CATEGORY_NAME}`"))
    return lines


# ═════════════════════ /role-panel ═════════════════════
POSITION_ROLES = [("GK", "🧤", 0x1ABC9C), ("DEF", "🛡️", 0x3498DB), ("MID", "⚙️", 0x9B59B6), ("FWD", "⚔️", 0xE74C3C)]


def _unsafe(role: discord.Role) -> bool:
    p = role.permissions
    return bool(p.administrator or p.manage_guild or p.manage_roles or p.manage_channels or p.kick_members
                or p.ban_members or p.manage_messages or p.mention_everyone or p.manage_webhooks)


class RoleButton(discord.ui.DynamicItem[discord.ui.Button], template=r"rp:(?P<rid>\d+)"):
    def __init__(self, rid: int, label: str = "role", emoji: str | None = None):
        super().__init__(discord.ui.Button(label=trunc(label, 80), emoji=emoji, style=discord.ButtonStyle.secondary,
                                           custom_id=f"rp:{rid}"))
        self.rid = rid

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(int(match["rid"]))

    async def callback(self, interaction: discord.Interaction):
        lang = resolve(interaction.client.db, interaction)
        guild, member = interaction.guild, interaction.user
        role = guild.get_role(self.rid)
        if role is None:
            return await send(interaction, embed=err(tx(lang, "ไม่พบยศนี้แล้ว", "That role no longer exists.")))
        if _unsafe(role) or role >= guild.me.top_role:
            return await send(interaction, embed=err(tx(
                lang, "บอทให้ยศนี้ไม่ได้ (สิทธิ์สูงเกินไป หรืออยู่สูงกว่ายศบอท) — แจ้งสตาฟฟ์",
                "The bot can't hand out this role (too powerful or above the bot's role) — tell staff.")))
        if role in member.roles:
            await member.remove_roles(role, reason="role-panel")
            msg = tx(lang, f"ถอดยศ {role.mention} แล้ว", f"Removed {role.mention}")
        else:
            await member.add_roles(role, reason="role-panel")
            msg = tx(lang, f"รับยศ {role.mention} แล้ว ✅", f"You now have {role.mention} ✅")
        await send(interaction, embed=ok(msg))


# ═════════════════════ สำรองข้อมูล / Backups ═════════════════════
def make_backup(db, directory: str, keep: int) -> Path:
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"clubbot-{datetime.now(config.TZ):%Y%m%d-%H%M%S}.db"
    db.backup_to(str(path))
    old = sorted(folder.glob("clubbot-*.db"))
    for stale in old[:-max(keep, 1)]:
        try:
            stale.unlink()
        except OSError:
            log.warning("could not delete old backup %s", stale)
    return path


def latest_backup_age(directory: str) -> float | None:
    files = sorted(Path(directory).glob("clubbot-*.db")) if Path(directory).exists() else []
    return time.time() - files[-1].stat().st_mtime if files else None


# ═════════════════════ COG ═════════════════════
class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.bot.add_dynamic_items(RoleButton)
        self.auto_backup.start()

    async def cog_unload(self):
        self.bot.remove_dynamic_items(RoleButton)
        self.auto_backup.cancel()

    @staticmethod
    def _is_admin(interaction: discord.Interaction) -> bool:
        return isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.administrator

    # ═════════════ /setup-server ═════════════
    @app_commands.command(
        name="setup-server",
        description=bi("Create the channels, roles & permissions the bot needs (admin)",
                       "สร้างห้อง ยศ และสิทธิ์ที่บอทต้องใช้ให้ครบ (แอดมิน)"))
    @app_commands.describe(confirm=bi("Tick to really create them (blank = preview only)",
                                      "ติ๊กเพื่อสร้างจริง (ไม่ติ๊ก = ดูตัวอย่างเฉยๆ)"))
    @app_commands.default_permissions(administrator=True)
    @lang_option
    async def setup_server(self, interaction: discord.Interaction, confirm: bool = False,
                           language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        guild = interaction.guild
        if not self._is_admin(interaction):
            return await send(interaction, embed=err(tx(lang, "คำสั่งนี้สำหรับ **แอดมิน** เท่านั้น",
                                                         "This command is for **administrators** only.")))
        plan = make_plan(guild)
        if plan_is_empty(plan):
            return await send(interaction, embed=ok(tx(lang, "เซิร์ฟเวอร์นี้มีห้องและยศครบแล้ว ไม่ต้องสร้างเพิ่ม 🎉",
                                                        "Everything already exists — nothing to create 🎉")))
        if not confirm:
            embed = make_embed(guild, "SETUP SERVER", color=Color.PURPLE,
                               title=tx(lang, "🧰  ตัวอย่างสิ่งที่จะสร้าง", "🧰  Preview of what will be created"),
                               description="\n".join(describe_plan(plan, lang)))
            embed.set_footer(text=tx(lang, "ยังไม่มีอะไรถูกสร้าง · รัน /setup-server confirm:True เพื่อสร้างจริง",
                                     "Nothing created yet · run /setup-server confirm:True to do it"))
            return await send(interaction, embed=embed)

        me = guild.me.guild_permissions
        missing = [name for flag, name in ((me.manage_channels, "Manage Channels"), (me.manage_roles, "Manage Roles"))
                   if not flag]
        if missing:
            return await send(interaction, embed=err(tx(lang, "บอทขาดสิทธิ์: ", "The bot is missing: ") + ", ".join(missing)))
        await interaction.response.defer(ephemeral=True, thinking=True)
        created, failed = await self.apply_plan(guild, plan, lang)
        embed = make_embed(guild, "SETUP SERVER", color=Color.WIN if not failed else Color.DRAW,
                           title=tx(lang, "🧰  ตั้งค่าเซิร์ฟเวอร์เสร็จแล้ว", "🧰  Server setup done"),
                           description="\n".join(f"✅ {c}" for c in created) or "—")
        if failed:
            embed.add_field(name=tx(lang, "⚠️  ทำไม่สำเร็จ", "⚠️  Failed"), value="\n".join(failed)[:1000], inline=False)
        embed.add_field(name=tx(lang, "👉  ขั้นต่อไป", "👉  Next"), value=tx(
            lang,
            "1) ลากยศบอทให้อยู่ **เหนือ** ยศที่สร้าง\n2) ให้ยศ Staff กับโค้ช/กัปตัน\n3) รัน `/setup-tryout` และ `/role-panel`\n4) `/setup-check` เช็กอีกรอบ",
            "1) Drag the bot's role **above** the new roles\n2) Give Staff to coaches/captains\n"
            "3) Run `/setup-tryout` and `/role-panel`\n4) `/setup-check` to verify"), inline=False)
        await send(interaction, embed=embed)
        await log_event(guild, make_embed(guild, "STAFF LOG", color=Color.PURPLE, title="🧰 /setup-server",
                                          description=f"by {interaction.user.mention}\n" + "\n".join(created)))

    async def apply_plan(self, guild: discord.Guild, plan: dict, lang: str) -> tuple[list[str], list[str]]:
        created: list[str] = []
        failed: list[str] = []
        new_roles: dict[str, discord.Role] = {}
        new_staff: list[discord.Role] = []

        for key in plan["roles"]:
            name = config.ROLES[key][0]
            colour, mention, hoist = ROLE_SPECS[key]
            try:
                new_roles[key] = await guild.create_role(name=name, colour=discord.Colour(colour), mentionable=mention,
                                                         hoist=hoist, reason="/setup-server")
                created.append(tx(lang, f"ยศ `{name}`", f"Role `{name}`"))
            except discord.HTTPException as e:
                failed.append(f"`{name}` — {e}")
        if plan["staff"]:
            try:
                new_staff.append(await guild.create_role(name=STAFF_ROLE_NAME, colour=discord.Colour(0xE74C3C),
                                                         hoist=True, reason="/setup-server"))
                created.append(tx(lang, f"ยศ `{STAFF_ROLE_NAME}`", f"Role `{STAFF_ROLE_NAME}`"))
            except discord.HTTPException as e:
                failed.append(f"`{STAFF_ROLE_NAME}` — {e}")

        staff = staff_roles(guild) + new_staff
        main_team = new_roles.get("main_team") or find_role(guild, "main_team")

        if plan["tickets"]:
            ow = {guild.default_role: discord.PermissionOverwrite(view_channel=False),
                  guild.me: discord.PermissionOverwrite(**BOT_PERMS, manage_channels=True)}
            for role in staff:
                ow[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
            try:
                await guild.create_category(TICKETS_CATEGORY_NAME, overwrites=ow, reason="/setup-server")
                created.append(tx(lang, f"หมวด `{TICKETS_CATEGORY_NAME}` (ซ่อน)", f"Category `{TICKETS_CATEGORY_NAME}` (private)"))
            except discord.HTTPException as e:
                failed.append(f"`{TICKETS_CATEGORY_NAME}` — {e}")

        categories: dict[str, discord.CategoryChannel] = {c.name: c for c in guild.categories}
        for cat_name, key, mode in plan["channels"]:
            try:
                if cat_name not in categories:
                    categories[cat_name] = await guild.create_category(cat_name, reason="/setup-server")
                    created.append(tx(lang, f"หมวด `{cat_name}`", f"Category `{cat_name}`"))
                th_t, en_t = TOPICS.get(key, ("", ""))
                await guild.create_text_channel(
                    config.CHANNELS[key][0], category=categories[cat_name], topic=tx(lang, th_t, en_t) or None,
                    overwrites=channel_overwrites(guild, mode, main_team, staff), reason="/setup-server")
                created.append(f"`#{config.CHANNELS[key][0]}`")
            except discord.HTTPException as e:
                failed.append(f"`#{config.CHANNELS[key][0]}` — {e}")
        return created, failed

    # ═════════════ /role-panel ═════════════
    @app_commands.command(
        name="role-panel",
        description=bi("Post a button panel so members can pick their ping / position roles",
                       "โพสต์แผงปุ่มให้สมาชิกกดรับยศแจ้งเตือน/ตำแหน่งเอง"))
    @app_commands.describe(
        channel=bi("Where to post (blank = this channel)", "ห้องที่จะโพสต์ (ว่าง = ห้องนี้)"),
        positions=bi("Also add position roles GK/DEF/MID/FWD (creates them if missing)",
                     "เพิ่มยศตำแหน่ง GK/DEF/MID/FWD ด้วย (สร้างให้ถ้ายังไม่มี)"))
    @lang_option
    async def role_panel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None,
                         positions: bool = False, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        guild = interaction.guild
        if not (self._is_admin(interaction) or interaction.user.guild_permissions.manage_roles):
            return await send(interaction, embed=err(tx(lang, "ต้องมีสิทธิ์ Manage Roles หรือเป็นแอดมิน",
                                                         "You need Manage Roles or Administrator.")))
        target = channel or interaction.channel
        if not can_send(target, guild.me):
            return await send(interaction, embed=err(tx(lang, "บอทส่งข้อความในห้องนั้นไม่ได้",
                                                         "The bot can't post in that channel.")))
        await interaction.response.defer(ephemeral=True, thinking=True)
        entries: list[tuple[discord.Role, str, str]] = []   # (role, emoji, คำอธิบาย)
        for key, emoji, th_d, en_d in (("scrim_ping", "🎮", "แจ้งเมื่อมีหาคู่ซ้อม", "Pinged for scrim requests"),
                                       ("match_ping", "🏆", "แจ้งก่อนแมตช์/นัดสำคัญ", "Pinged before matches & big events")):
            role = find_role(guild, key)
            if role:
                entries.append((role, emoji, tx(lang, th_d, en_d)))
        made = []
        if positions:
            for name, emoji, colour in POSITION_ROLES:
                role = discord.utils.get(guild.roles, name=name)
                if role is None:
                    try:
                        role = await guild.create_role(name=name, colour=discord.Colour(colour), reason="/role-panel")
                        made.append(name)
                    except discord.HTTPException:
                        continue
                entries.append((role, emoji, tx(lang, "ตำแหน่งที่ถนัด", "Your preferred position")))
        entries = [e for e in entries if not _unsafe(e[0]) and e[0] < guild.me.top_role]
        if not entries:
            return await send(interaction, embed=err(tx(
                lang, "ไม่มียศให้ทำปุ่ม — รัน /setup-server ก่อน หรือเช็กว่ายศบอทอยู่เหนือยศเหล่านั้น",
                "No roles to put on the panel — run /setup-server first, or move the bot's role above them.")))
        embed = make_embed(guild, "ROLE PANEL", color=Color.BRAND, timestamp=False,
                           title=tx(lang, "🎭  เลือกยศของคุณ", "🎭  Pick your roles"),
                           description=tx(lang, "กดปุ่มเพื่อ **รับ** ยศ กดซ้ำเพื่อ **ถอด**", "Press a button to **get** a role, again to **drop** it")
                           + "\n\n" + "\n".join(f"{emo} {role.mention} — {desc}" for role, emo, desc in entries))
        view = discord.ui.View(timeout=None)
        for role, emoji, _ in entries[:25]:
            view.add_item(RoleButton(role.id, role.name, emoji))
        msg = await target.send(embed=embed, view=view)
        note = tx(lang, f"โพสต์แผงยศแล้ว → {msg.jump_url}", f"Role panel posted → {msg.jump_url}")
        if made:
            note += tx(lang, f"\nสร้างยศใหม่: {', '.join(made)}", f"\nCreated roles: {', '.join(made)}")
        await send(interaction, embed=ok(note))

    # ═════════════ /backup ═════════════
    @app_commands.command(name="backup", description=bi("Back up the database now and send you the file (admin)",
                                                        "สำรองฐานข้อมูลตอนนี้และส่งไฟล์ให้ (แอดมิน)"))
    @app_commands.default_permissions(administrator=True)
    @lang_option
    async def backup(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        if not self._is_admin(interaction):
            return await send(interaction, embed=err(tx(lang, "คำสั่งนี้สำหรับ **แอดมิน** เท่านั้น",
                                                         "This command is for **administrators** only.")))
        await interaction.response.defer(ephemeral=True, thinking=True)
        path = make_backup(self.db, config.BACKUP_DIR, config.BACKUP_KEEP)
        size = path.stat().st_size
        note = tx(lang, f"สำรองแล้ว: `{path.name}` ({size / 1024:.0f} KB) · เก็บในโฟลเดอร์ `{config.BACKUP_DIR}` ของบอท",
                  f"Backed up: `{path.name}` ({size / 1024:.0f} KB) · stored in the bot's `{config.BACKUP_DIR}` folder")
        if size <= 8 * 1024 * 1024:
            await interaction.followup.send(embed=ok(note), file=discord.File(str(path)), ephemeral=True)
        else:
            await interaction.followup.send(embed=ok(note + tx(lang, "\n(ไฟล์ใหญ่เกินจะแนบ — ดึงจากเครื่องที่รันบอท)",
                                                                "\n(too large to attach — grab it from the bot's machine)")),
                                            ephemeral=True)

    @tasks.loop(hours=1)
    async def auto_backup(self):
        age = latest_backup_age(config.BACKUP_DIR)
        if age is None or age >= 23 * 3600:
            try:
                path = make_backup(self.db, config.BACKUP_DIR, config.BACKUP_KEEP)
                log.info("Auto backup → %s", path)
            except Exception:
                log.exception("auto backup failed")

    @auto_backup.before_loop
    async def _before(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Admin(bot))
