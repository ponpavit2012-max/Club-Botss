"""
🪪 /card — การ์ดนักเตะสไตล์ FIFA เป็นรูปภาพ (Player card image, Thai / English)
เรตติ้งคำนวณจากสถิติที่บอทบันทึกเอง: ประตู · แอสซิสต์ · MOTM · ความน่าเชื่อถือ · ฟอร์ม · จำนวนนัด
ไม่มี Pillow → ส่งเป็น embed ข้อความแทน
"""
from __future__ import annotations

import io
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils import cardbuild
from utils.guild import lang_option, send
from utils.i18n import bi, resolve, tx
from utils.theme import Color, club_name, make_embed


class Cards(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    @app_commands.command(
        name="card",
        description=bi("FIFA-style player card image from your club stats", "การ์ดนักเตะสไตล์ FIFA จากสถิติสโมสรของคุณ"))
    @app_commands.describe(member=bi("Player (blank = yourself)", "นักเตะ (ไม่ใส่ = ตัวเอง)"))
    @lang_option
    async def card(self, interaction: discord.Interaction, member: discord.Member | None = None,
                   language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        member = member or interaction.user
        await interaction.response.defer(thinking=True)
        data, ovr = await cardbuild.build_card_bytes(self.db, interaction.guild, member)
        if data:
            embed = make_embed(interaction.guild, "PLAYER CARD", color=Color.GOLD, timestamp=False,
                               description=tx(lang, f"{member.mention} · เรตติ้งรวม **{ovr}**",
                                              f"{member.mention} · overall **{ovr}**"))
            embed.set_image(url="attachment://card.png")
            embed.set_footer(text=tx(lang, "เรตติ้งมาจากสถิติที่บันทึกในบอทเท่านั้น (ไม่ใช่ค่าพลังในเกม)",
                                     "Ratings come only from stats logged in the bot (not in-game attributes)"))
            return await interaction.followup.send(embed=embed, file=discord.File(io.BytesIO(data), filename="card.png"))
        # ไม่มี Pillow → embed ข้อความ
        _, stats, _ = cardbuild.compute(self.db, interaction.guild.id, member.id)
        embed = make_embed(interaction.guild, "PLAYER CARD", color=Color.GOLD,
                           title=f"🪪  {member.display_name} · {ovr}",
                           description="\n".join(f"`{k}` **{v}**" for k, v in stats))
        embed.set_thumbnail(url=member.display_avatar.url)
        await interaction.followup.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Cards(bot))
