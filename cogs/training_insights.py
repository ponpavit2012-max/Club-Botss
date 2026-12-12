from __future__ import annotations
from datetime import date, datetime, time, timedelta
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
import config
from utils.guild import lang_option, send
from utils.i18n import bi, resolve, tx
from utils.theme import Color, err, make_embed

class ReportRangeError(ValueError):
    pass

def resolve_report_range(now: datetime, days: str | None, start_date: str | None, end_date: str | None, tz) -> tuple[int, int]:
    local_now = now.astimezone(tz)
    if start_date is not None or end_date is not None:
        if not start_date or not end_date:
            raise ReportRangeError("Both custom start and end dates are required")
        try:
            start_day, end_day = date.fromisoformat(start_date), date.fromisoformat(end_date)
        except ValueError as exc:
            raise ReportRangeError("Dates must use YYYY-MM-DD format") from exc
        if start_day > end_day:
            raise ReportRangeError("Start date must not be after end date")
        if end_day > local_now.date():
            raise ReportRangeError("End date must not be in the future")
    else:
        try: count = int(days or "30")
        except (TypeError, ValueError) as exc: raise ReportRangeError("Choose 7, 30, or 90 days") from exc
        if count not in (7, 30, 90): raise ReportRangeError("Choose 7, 30, or 90 days")
        end_day = local_now.date(); start_day = end_day - timedelta(days=count - 1)
    start = datetime.combine(start_day, time.min, tzinfo=tz)
    end = datetime.combine(end_day + timedelta(days=1), time.min, tzinfo=tz)
    return int(start.timestamp()), int(end.timestamp())

class TrainingInsights(commands.Cog):
    def __init__(self, bot): self.bot, self.db = bot, bot.db

    @staticmethod
    def build_report_embeds(guild, lang, data):
        labels = {"present": tx(lang,"มา","Present"), "unavailable": tx(lang,"ไม่ว่าง","Unavailable"), "unsure": tx(lang,"ไม่แน่ใจ","Unsure"), "no_response": tx(lang,"ไม่ตอบ","No response")}
        fields = []
        for tid, counts in data.items():
            total = sum(counts.values())
            value = "\n".join(f"{labels[k]}: {v} ({v*100//total if total else 0}%)" for k,v in counts.items())
            fields.append((tx(lang,f"ซ้อม #{tid}",f"Training #{tid}"),value))
        embeds=[]
        for start in range(0,len(fields),25):
            embed=make_embed(guild,"TRAINING INSIGHTS",color=Color.BRAND,title=tx(lang,"สรุปการซ้อม","Training summary"))
            for name,value in fields[start:start+25]: embed.add_field(name=name,value=value,inline=True)
            embeds.append(embed)
        return embeds

    def summarize(self, guild_id: int, start_ts: int, end_ts: int) -> dict[int, dict[str, int]]:
        roster = {r["user_id"] for r in self.db.get_roster(guild_id)}
        summaries = {}
        for row in self.db.training_insight_rows(guild_id, start_ts, end_ts):
            tid = row["training_id"]
            current = summaries.setdefault(tid, {"present": 0, "unavailable": 0, "unsure": 0, "no_response": len(roster)})
            if row["user_id"] is not None and row["user_id"] in roster:
                status = {"yes": "present", "no": "unavailable", "maybe": "unsure"}.get(row["status"])
                if status:
                    current[status] += 1; current["no_response"] -= 1
        return summaries

    @app_commands.command(name="training-insights", description=bi("Summarize training attendance", "สรุปภาพรวมการเข้าซ้อม"))
    @app_commands.describe(days=bi("Quick range; custom dates override this", "ช่วงด่วน; ถ้าระบุวันเองจะใช้วันเอง"), start_date=bi("Custom start date YYYY-MM-DD", "วันเริ่มต้น YYYY-MM-DD"), end_date=bi("Custom end date YYYY-MM-DD (inclusive)", "วันสิ้นสุด YYYY-MM-DD (นับรวมวันสุดท้าย)"))
    @app_commands.choices(days=[app_commands.Choice(name=bi("Last 7 days", "7 วันล่าสุด"), value="7"), app_commands.Choice(name=bi("Last 30 days", "30 วันล่าสุด"), value="30"), app_commands.Choice(name=bi("Last 90 days", "90 วันล่าสุด"), value="90")])
    @lang_option
    async def report(self, interaction: discord.Interaction, days: Optional[app_commands.Choice[str]] = None, start_date: str | None = None, end_date: str | None = None, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        try: start, end = resolve_report_range(datetime.now(config.TZ), days.value if days else None, start_date, end_date, config.TZ)
        except ReportRangeError:
            return await send(interaction, embed=err(tx(lang, "ช่วงวันไม่ถูกต้อง: เลือก 7/30/90 วัน หรือกรอกวันเริ่มและวันสิ้นสุด YYYY-MM-DD ให้ครบคู่ โดยวันสิ้นสุดต้องไม่เกินวันนี้", "Invalid range: choose 7/30/90 days or provide both YYYY-MM-DD dates; end date cannot be in the future.")))
        data = self.summarize(interaction.guild_id, start, end)
        embeds = self.build_report_embeds(interaction.guild, lang, data)
        if not embeds:
            embed=make_embed(interaction.guild,"TRAINING INSIGHTS",color=Color.BRAND,title=tx(lang,"สรุปการซ้อม","Training summary"))
            embed.description=tx(lang,"ไม่มีข้อมูลการซ้อมในช่วงนี้","No training data in this period.")
            embeds=[embed]
        period=f"{discord.utils.format_dt(datetime.fromtimestamp(start,config.TZ),style='d')} – {discord.utils.format_dt(datetime.fromtimestamp(end-1,config.TZ),style='d')}"
        for index,embed in enumerate(embeds):
            embed.description=period + (f" · {index+1}/{len(embeds)}" if len(embeds)>1 else "")
        await send(interaction, embed=embeds[0])
        for embed in embeds[1:]:
            await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot): await bot.add_cog(TrainingInsights(bot))
