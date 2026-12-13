from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils.guild import is_staff, lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.theme import Color, err, make_embed, ok

AVAILABILITY_ROLE_IDS = {1578819049171984394, 1578819047330545715}


class AvailabilityBoardButton(discord.ui.DynamicItem[discord.ui.Button], template=r"avail:(?P<action>ready|resting|away|list|refresh)"):
    def __init__(self, action: str, lang: str = "th"):
        labels = {
            "ready": ("พร้อม", "Ready"),
            "resting": ("พัก", "Resting"),
            "away": ("ไม่อยู่", "Away"),
            "list": ("ดูรายชื่อ", "View list"),
            "refresh": ("รีเฟรช", "Refresh"),
        }
        emojis = {"ready": "✅", "resting": "🛌", "away": "🚫", "list": "👥", "refresh": "🔄"}
        styles = {
            "ready": discord.ButtonStyle.success,
            "resting": discord.ButtonStyle.secondary,
            "away": discord.ButtonStyle.danger,
            "list": discord.ButtonStyle.primary,
            "refresh": discord.ButtonStyle.secondary,
        }
        super().__init__(discord.ui.Button(label=tx(lang, *labels[action]), emoji=emojis[action], style=styles[action], custom_id=f"avail:{action}"))
        self.action = action

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        cog = interaction.client.get_cog("Availability")
        row = cog.db.get_feature_board(interaction.guild_id, "availability_daily") if cog else None
        return cls(match["action"], row["lang"] if row else "th")

    async def callback(self, interaction):
        await interaction.client.get_cog("Availability").handle_board_action(interaction, self.action)


class AvailabilityBoardView(discord.ui.View):
    def __init__(self, guild_id: int, local_date: str, lang: str):
        super().__init__(timeout=None)
        self.guild_id, self.local_date, self.lang = guild_id, local_date, lang
        for action in ("ready", "resting", "away", "list", "refresh"):
            self.add_item(AvailabilityBoardButton(action, lang))


class Availability(commands.Cog):
    def __init__(self, bot):
        self.bot, self.db = bot, bot.db

    @staticmethod
    def availability_member_count(members) -> int:
        return len({
            member.id
            for member in members
            if any(role.id in AVAILABILITY_ROLE_IDS for role in getattr(member, "roles", []))
        })

    @staticmethod
    def local_date(now: datetime, tz) -> str:
        return now.astimezone(tz).date().isoformat()

    @staticmethod
    def local_day_bounds(now: datetime, tz) -> tuple[int, int]:
        local = now.astimezone(tz)
        tomorrow = local.date() + timedelta(days=1)
        end = datetime.combine(tomorrow, time.min, tzinfo=tz)
        start = datetime.combine(local.date(), time.min, tzinfo=tz)
        return int(start.timestamp()), int(end.timestamp())

    @staticmethod
    def build_daily_board_embed(guild, lang, local_date, rows, roster_count, members=None):
        counts = {status: sum(1 for row in rows if row["status"] == status) for status in ("ready", "resting", "away")}
        status_members = {
            status: [f"<@{row['user_id']}>" for row in rows if row["status"] == status]
            for status in counts
        }
        embed = make_embed(
            guild,
            "ROSTER AVAILABILITY",
            color=Color.BRAND,
            title=f"📅  {tx(lang, 'สถานะนักเตะ', 'Roster Availability')} · {local_date}",
            description=tx(lang, "อัปเดตสถานะของคุณสำหรับวันนี้ได้จากปุ่มด้านล่าง", "Set your availability for today using the buttons below."),
        )
        embed.add_field(name=f"✅  {tx(lang, 'พร้อม', 'Ready')} ({counts['ready']})", value="\n".join(status_members["ready"]) or "—", inline=True)
        embed.add_field(name=f"🛌  {tx(lang, 'พัก', 'Resting')} ({counts['resting']})", value="\n".join(status_members["resting"]) or "—", inline=True)
        embed.add_field(name=f"🚫  {tx(lang, 'ไม่อยู่', 'Away')} ({counts['away']})", value="\n".join(status_members["away"]) or "—", inline=True)
        member_count = Availability.availability_member_count(members) if members is not None else roster_count
        no_response = max(0, member_count - len(rows))
        embed.add_field(
            name=f"⏳  {tx(lang, 'ยังไม่ตอบ', 'No response')} ({no_response})",
            value=tx(lang, "กดปุ่มเพื่อแจ้งสถานะของคุณ", "Use a button to set your status."),
            inline=False,
        )
        if guild and getattr(guild, "icon", None):
            embed.set_thumbnail(url=guild.icon.url)
        embed.set_footer(text=tx(lang, "Availability · อัปเดตด้วยปุ่มด้านล่าง", "Availability · Update with the buttons below"))
        return embed

    @staticmethod
    def build_daily_board_view(guild_id: int, local_date: str, lang: str):
        return AvailabilityBoardView(guild_id, local_date, lang)

    @staticmethod
    def build_availability_embeds(guild, lang, rows):
        labels = {"ready": tx(lang, "พร้อม", "Ready"), "resting": tx(lang, "พัก", "Resting"), "away": tx(lang, "ไม่อยู่", "Away")}
        embeds = []
        description = ""
        for row in rows:
            entry = f"{labels[row['status']]} <@{row['user_id']}>" + (f" — {row['note']}" if row['note'] else "")
            if description and len(description) + 1 + len(entry) > 3900:
                embed = make_embed(guild, "ROSTER AVAILABILITY", color=Color.BRAND, title=tx(lang, "สถานะนักเตะวันนี้", "Today's player availability"), description=description)
                embeds.append(embed)
                description = ""
            description = (description + "\n" if description else "") + entry
        if description or not embeds:
            embed = make_embed(guild, "ROSTER AVAILABILITY", color=Color.BRAND, title=tx(lang, "สถานะนักเตะวันนี้", "Today's player availability"), description=description or tx(lang, "ยังไม่มีสถานะ", "No availability set."))
            embeds.append(embed)
        return embeds

    async def handle_board_action(self, interaction: discord.Interaction, action: str):
        row = self.db.get_feature_board(interaction.guild_id, "availability_daily")
        if not row or interaction.guild_id != row["guild_id"]:
            return await send(interaction, content=tx("th", "ยังไม่ได้ตั้งค่าบอร์ด", "The availability board is not configured."))
        if action in ("ready", "resting", "away"):
            now = datetime.now(timezone.utc)
            start, end = self.local_day_bounds(now, config.TZ)
            self.db.set_availability(interaction.guild_id, interaction.user.id, action, None, int(now.timestamp()), start, end)
        await self.refresh_board(interaction.guild, row["lang"])
        await send(interaction, content=tx(row["lang"], "อัปเดตบอร์ดแล้ว", "Availability board updated."))

    async def refresh_board(self, guild, lang=None):
        row = self.db.get_feature_board(guild.id, "availability_daily")
        if not row:
            return None
        now = datetime.now(timezone.utc)
        current_lang = lang or row["lang"]
        local_date = self.local_date(now, config.TZ)
        embed = self.build_daily_board_embed(
            guild,
            current_lang,
            local_date,
            self.db.list_availability(guild.id, int(now.timestamp())),
            len(self.db.get_roster(guild.id)),
            members=getattr(guild, "members", []),
        )
        channel = guild.get_channel(row["channel_id"])
        if not channel:
            return None
        message = channel.get_partial_message(row["message_id"])
        await message.edit(embed=embed, view=self.build_daily_board_view(guild.id, local_date, current_lang))
        self.db.set_feature_board(guild.id, "availability_daily", row["channel_id"], row["message_id"], local_date, current_lang)
        return message

    async def ensure_daily_board(self, guild, channel=None, lang=None):
        row = self.db.get_feature_board(guild.id, "availability_daily")
        channel = channel or (guild.get_channel(row["channel_id"]) if row else None)
        if row and channel:
            try:
                return await self.refresh_board(guild, lang)
            except discord.NotFound:
                pass
        if not channel:
            return None
        current_lang = lang or (row["lang"] if row else "th")
        now = datetime.now(timezone.utc)
        local_date = self.local_date(now, config.TZ)
        message = await channel.send(
            embed=self.build_daily_board_embed(
                guild,
                current_lang,
                local_date,
                self.db.list_availability(guild.id, int(now.timestamp())),
                len(self.db.get_roster(guild.id)),
                members=getattr(guild, "members", []),
            ),
            view=self.build_daily_board_view(guild.id, local_date, current_lang),
        )
        self.db.set_feature_board(guild.id, "availability_daily", message.channel.id, message.id, local_date, current_lang)
        return message

    @app_commands.command(name="availability-refresh", description=bi("Refresh the daily availability board", "รีเฟรชบอร์ดสถานะประจำวัน"))
    @lang_option
    @staff_only()
    async def refresh_command(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        message = await self.ensure_daily_board(interaction.guild, interaction.channel, lang)
        await send(interaction, content=tx(lang, "รีเฟรชบอร์ดแล้ว" if message else "ยังสร้างบอร์ดไม่ได้", "Board refreshed." if message else "The board could not be created."))

    @app_commands.command(name="availability-board", description=bi("Post a daily availability board", "สร้างบอร์ดสถานะนักเตะประจำวัน"))
    @lang_option
    @staff_only()
    async def board(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        local_date = self.local_date(datetime.now(timezone.utc), config.TZ)
        embed = self.build_daily_board_embed(
            interaction.guild,
            lang,
            local_date,
            self.db.list_availability(interaction.guild_id, int(datetime.now(timezone.utc).timestamp())),
            len(self.db.get_roster(interaction.guild_id)),
            members=getattr(interaction.guild, "members", []),
        )
        message = await interaction.channel.send(embed=embed, view=self.build_daily_board_view(interaction.guild_id, local_date, lang))
        self.db.set_feature_board(interaction.guild_id, "availability_daily", message.channel.id, message.id, local_date, lang)
        await send(interaction, content=tx(lang, "สร้างบอร์ดสถานะแล้ว", "Availability board created."))

    @app_commands.command(name="availability", description=bi("Set your availability for today", "ตั้งสถานะความพร้อมของวันนี้"))
    @app_commands.describe(status=bi("Availability", "สถานะ"), note=bi("Optional note", "หมายเหตุ (ไม่บังคับ)"))
    @app_commands.choices(status=[app_commands.Choice(name=bi("✅ Ready", "✅ พร้อม"), value="ready"), app_commands.Choice(name=bi("🛌 Resting", "🛌 พัก"), value="resting"), app_commands.Choice(name=bi("🚫 Away", "🚫 ไม่อยู่"), value="away")])
    @lang_option
    async def set_status(self, interaction: discord.Interaction, status: app_commands.Choice[str], note: str | None = None, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        now = datetime.now(timezone.utc)
        start, end = self.local_day_bounds(now, config.TZ)
        self.db.set_availability(interaction.guild_id, interaction.user.id, status.value, note[:160] if note else None, int(now.timestamp()), start, end)
        await send(interaction, embed=ok(tx(lang, "บันทึกสถานะถึงสิ้นวันนี้แล้ว", "Availability saved until local midnight.")))

    @app_commands.command(name="availability-list", description=bi("List current player availability", "ดูสถานะความพร้อมของนักเตะ"))
    @app_commands.describe(status=bi("Filter by status", "กรองตามสถานะ"))
    @app_commands.choices(status=[app_commands.Choice(name=bi("Ready", "พร้อม"), value="ready"), app_commands.Choice(name=bi("Resting", "พัก"), value="resting"), app_commands.Choice(name=bi("Away", "ไม่อยู่"), value="away")])
    @lang_option
    async def list_status(self, interaction: discord.Interaction, status: app_commands.Choice[str] | None = None, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        if not is_staff(interaction.user):
            return await send(interaction, content=tx(lang, "ดูรายการได้เฉพาะสตาฟฟ์", "Only staff can view the list."))
        rows = self.db.list_availability(interaction.guild_id, int(datetime.now(timezone.utc).timestamp()), status.value if status else None)
        embeds = self.build_availability_embeds(interaction.guild, lang, rows)
        await send(interaction, embed=embeds[0])
        for embed in embeds[1:]:
            await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot):
    bot.add_dynamic_items(AvailabilityBoardButton)
    await bot.add_cog(Availability(bot))
