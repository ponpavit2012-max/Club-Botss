from __future__ import annotations
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from utils.guild import is_staff, lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.theme import err, ok


def format_checked_in_messages(lang, rows, limit=1900):
    header = tx(lang, "เช็กอินแล้ว", "Checked in")
    messages, current = [], header
    for row in rows:
        if not row["checked_in"]:
            continue
        entry = f"<@{row['user_id']}>"
        if len(current) + len(entry) + 1 > limit:
            messages.append(current)
            current = header + "\n" + entry
        else:
            current += "\n" + entry
    return messages + [current] if current != header or not messages else [header]


class MatchCheckin(commands.Cog):
    def __init__(self, bot): self.bot, self.db = bot, bot.db

    @app_commands.command(name="match-checkin", description=bi("Check in for a Matchday Hub", "เช็กอินสำหรับ Matchday Hub"))
    @app_commands.describe(matchday_id=bi("Matchday Hub ID", "หมายเลข Matchday Hub"))
    @lang_option
    async def checkin(self, interaction: discord.Interaction, matchday_id: app_commands.Range[int, 1], language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        row = self.db.get_matchday(matchday_id)
        if not row or row["guild_id"] != interaction.guild_id:
            return await send(interaction, embed=err(tx(lang, "ไม่พบ Matchday Hub นี้", "Matchday Hub not found.")))
        if row["status"] != "scheduled" or not self.db.match_checkin_is_open(matchday_id):
            return await send(interaction, embed=err(tx(lang, "ยังไม่เปิดหรือปิดเช็กอินแล้ว", "Check-in is not open or has closed.")))
        self.db.set_match_checkin(matchday_id, interaction.user.id, True)
        await send(interaction, embed=ok(tx(lang, "เช็กอินเรียบร้อยแล้ว", "Check-in recorded.")))

    @app_commands.command(name="match-checkin-open", description=bi("Open check-in for a Matchday Hub", "เปิดเช็กอินให้ Matchday Hub"))
    @app_commands.describe(matchday_id=bi("Matchday Hub ID", "หมายเลข Matchday Hub"))
    @lang_option
    @staff_only()
    async def open(self, interaction: discord.Interaction, matchday_id: app_commands.Range[int, 1], language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        row = self.db.get_matchday(matchday_id)
        if not row or row["guild_id"] != interaction.guild_id:
            return await send(interaction, embed=err(tx(lang, "ไม่พบ Matchday Hub นี้", "Matchday Hub not found.")))
        if row["status"] != "scheduled":
            return await send(interaction, embed=err(tx(lang, "แมตช์นี้ปิดแล้ว", "This matchday is closed.")))
        self.db.set_match_checkin_open(matchday_id, True)
        await send(interaction, embed=ok(tx(lang, f"เปิดเช็กอินสำหรับ #{matchday_id} แล้ว", f"Check-in opened for #{matchday_id}.")))

    @app_commands.command(name="match-checkin-close", description=bi("Close check-in for a Matchday Hub", "ปิดเช็กอิน Matchday Hub"))
    @app_commands.describe(matchday_id=bi("Matchday Hub ID", "หมายเลข Matchday Hub"))
    @lang_option
    @staff_only()
    async def close(self, interaction: discord.Interaction, matchday_id: app_commands.Range[int, 1], language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        row = self.db.get_matchday(matchday_id)
        if not row or row["guild_id"] != interaction.guild_id:
            return await send(interaction, embed=err(tx(lang, "ไม่พบ Matchday Hub นี้", "Matchday Hub not found.")))
        self.db.set_match_checkin_open(matchday_id, False)
        checked = self.db.list_matchday_checkins(matchday_id)
        count = sum(bool(r["checked_in"]) for r in checked)
        messages = format_checked_in_messages(lang, checked)
        first_body = messages[0].split("\n", 1)[1] if "\n" in messages[0] else "—"
        messages[0] = tx(lang, f"เช็กอินแล้ว ({count}):\n{first_body}", f"Checked in ({count}):\n{first_body}")
        await send(interaction, content=messages[0])
        for message in messages[1:]:
            await interaction.followup.send(content=message, ephemeral=True)
        return

async def setup(bot): await bot.add_cog(MatchCheckin(bot))
