from __future__ import annotations

from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.feature_ui import build_feature_embed
from utils.guild import lang_option, send
from utils.i18n import bi, resolve, tx
from utils.theme import Color, err


class ClubInsights:
    def __init__(self, db):
        self.db = db

    def summarize(self, guild_id: int, start_ts: int, end_ts: int) -> dict:
        roster = {row["user_id"] for row in self.db.get_roster(guild_id)}
        training = {}
        for row in self.db.training_insight_rows(guild_id, start_ts, end_ts):
            item = training.setdefault(row["training_id"], {"present": 0, "unavailable": 0, "unsure": 0, "no_response": len(roster)})
            if row["user_id"] is not None and row["user_id"] in roster:
                status = {"yes": "present", "no": "unavailable", "maybe": "unsure"}.get(row["status"])
                if status:
                    item[status] += 1
                    item["no_response"] -= 1
        fixtures = self.db._all("SELECT * FROM fixtures WHERE guild_id=? AND start_ts>=? AND start_ts<?", (guild_id, start_ts, end_ts))
        matches = self.db._all("SELECT * FROM matches WHERE guild_id=? AND created_at>=? AND created_at<?", (guild_id, start_ts, end_ts))
        wins = sum(row["our_score"] > row["their_score"] for row in matches)
        draws = sum(row["our_score"] == row["their_score"] for row in matches)
        losses = sum(row["our_score"] < row["their_score"] for row in matches)
        goals = assists = 0
        for match in matches:
            events = self.db._all("SELECT kind,count FROM match_events WHERE match_id=?", (match["id"],))
            goals += sum(row["count"] for row in events if row["kind"] == "goal")
            assists += sum(row["count"] for row in events if row["kind"] == "assist")
        polls = self.db._all("SELECT * FROM polls WHERE guild_id=? AND created_at>=? AND created_at<?", (guild_id, start_ts, end_ts))
        return {
            "roster": {"count": len(roster)},
            "training": training,
            "fixtures": {"count": len(fixtures)},
            "matches": {"played": len(matches), "wins": wins, "draws": draws, "losses": losses},
            "events": {"goals": goals, "assists": assists},
            "polls": {"count": len(polls)},
        }

    @staticmethod
    def build_report(guild, lang, summary, start_ts, end_ts):
        description = tx(lang, f"ช่วงข้อมูล: <t:{start_ts}:d> ถึง <t:{end_ts}:d>\nแหล่งข้อมูล: roster, training, fixtures, matches, match_events, polls", f"Period: <t:{start_ts}:d> to <t:{end_ts}:d>\nSource: roster, training, fixtures, matches, match_events, polls")
        embed = build_feature_embed(guild, "CLUB INSIGHTS", lang, tx(lang, "วิเคราะห์ข้อมูลสโมสร", "Club insights"), description, color=Color.BRAND)
        matches = summary["matches"]
        embed.add_field(name=tx(lang, "ผลแข่ง", "Matches"), value=f"{matches['wins']}W / {matches['draws']}D / {matches['losses']}L", inline=True)
        embed.add_field(name=tx(lang, "ประตู/แอสซิสต์", "Goals / assists"), value=f"{summary['events']['goals']} / {summary['events']['assists']}", inline=True)
        embed.add_field(name=tx(lang, "แมตช์ใน schedule เดิม", "Legacy fixtures"), value=str(summary["fixtures"]["count"]), inline=True)
        return embed


class ClubInsightsCog(commands.Cog):
    def __init__(self, bot):
        self.bot, self.reporter = bot, ClubInsights(bot.db)

    @app_commands.command(name="club-insights", description=bi("Analyze club and legacy data", "วิเคราะห์ข้อมูลสโมสรและข้อมูลเดิม"))
    @app_commands.describe(start_ts=bi("Start Unix timestamp", "เวลาเริ่มแบบ Unix timestamp"), end_ts=bi("End Unix timestamp", "เวลาสิ้นสุดแบบ Unix timestamp"))
    @lang_option
    async def report(self, interaction: discord.Interaction, start_ts: int, end_ts: int, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.bot.db, interaction, language)
        if start_ts >= end_ts:
            return await send(interaction, embed=err(tx(lang, "ช่วงเวลาไม่ถูกต้อง", "Invalid time range.")))
        summary = self.reporter.summarize(interaction.guild_id, start_ts, end_ts)
        await send(interaction, embed=self.reporter.build_report(interaction.guild, lang, summary, start_ts, end_ts))


async def setup(bot):
    await bot.add_cog(ClubInsightsCog(bot))
