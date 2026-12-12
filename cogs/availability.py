from __future__ import annotations
from datetime import datetime, time, timedelta, timezone
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
import config
from utils.guild import is_staff, lang_option, send
from utils.i18n import bi, resolve, tx
from utils.theme import Color, make_embed, ok, err

class Availability(commands.Cog):
    @staticmethod
    def build_availability_embeds(guild, lang, rows):
        labels={"ready":tx(lang,"พร้อม","Ready"),"resting":tx(lang,"พัก","Resting"),"away":tx(lang,"ไม่อยู่","Away")}
        embeds=[]
        description=""
        for row in rows:
            entry=f"{labels[row['status']]} <@{row['user_id']}>"+(f" — {row['note']}" if row['note'] else "")
            if description and len(description)+1+len(entry)>3900:
                embed=make_embed(guild,"ROSTER AVAILABILITY",color=Color.BRAND,title=tx(lang,"สถานะนักเตะวันนี้","Today's player availability"))
                embed.description=description
                embeds.append(embed)
                description=""
            description=(description+"\n" if description else "")+entry
        if description or not embeds:
            embed=make_embed(guild,"ROSTER AVAILABILITY",color=Color.BRAND,title=tx(lang,"สถานะนักเตะวันนี้","Today's player availability"))
            embed.description=description or tx(lang,"ยังไม่มีสถานะ","No availability set.")
            embeds.append(embed)
        return embeds

    def __init__(self, bot): self.bot,self.db=bot,bot.db
    @staticmethod
    def local_day_bounds(now: datetime, tz) -> tuple[int,int]:
        local=now.astimezone(tz); tomorrow=local.date()+timedelta(days=1)
        end=datetime.combine(tomorrow,time.min,tzinfo=tz)
        start=datetime.combine(local.date(),time.min,tzinfo=tz)
        return int(start.timestamp()),int(end.timestamp())
    @app_commands.command(name="availability",description=bi("Set your availability for today","ตั้งสถานะความพร้อมของวันนี้"))
    @app_commands.describe(status=bi("Availability","สถานะ"),note=bi("Optional note","หมายเหตุ (ไม่บังคับ)"))
    @app_commands.choices(status=[app_commands.Choice(name=bi("✅ Ready","✅ พร้อม"),value="ready"),app_commands.Choice(name=bi("🛌 Resting","🛌 พัก"),value="resting"),app_commands.Choice(name=bi("🚫 Away","🚫 ไม่อยู่"),value="away")])
    @lang_option
    async def set_status(self,interaction:discord.Interaction,status:app_commands.Choice[str],note:str|None=None,language:Optional[app_commands.Choice[str]]=None):
        lang=resolve(self.db,interaction,language); now=datetime.now(timezone.utc); start,end=self.local_day_bounds(now,config.TZ)
        self.db.set_availability(interaction.guild_id,interaction.user.id,status.value,note[:160] if note else None,int(now.timestamp()),start,end)
        await send(interaction,embed=ok(tx(lang,"บันทึกสถานะถึงสิ้นวันนี้แล้ว","Availability saved until local midnight.")))
    @app_commands.command(name="availability-list",description=bi("List current player availability","ดูสถานะความพร้อมของนักเตะ"))
    @app_commands.describe(status=bi("Filter by status","กรองตามสถานะ"))
    @app_commands.choices(status=[app_commands.Choice(name=bi("Ready","พร้อม"),value="ready"),app_commands.Choice(name=bi("Resting","พัก"),value="resting"),app_commands.Choice(name=bi("Away","ไม่อยู่"),value="away")])
    @lang_option
    async def list_status(self,interaction:discord.Interaction,status:app_commands.Choice[str]|None=None,language:Optional[app_commands.Choice[str]]=None):
        lang=resolve(self.db,interaction,language)
        if not is_staff(interaction.user): return await send(interaction,content=tx(lang,"ดูรายการได้เฉพาะสตาฟฟ์","Only staff can view the list."))
        rows=self.db.list_availability(interaction.guild_id,int(datetime.now(timezone.utc).timestamp()),status.value if status else None)
        embeds=self.build_availability_embeds(interaction.guild,lang,rows)
        await send(interaction,embed=embeds[0])
        for embed in embeds[1:]: await interaction.followup.send(embed=embed,ephemeral=True)


async def setup(bot):
    await bot.add_cog(Availability(bot))
