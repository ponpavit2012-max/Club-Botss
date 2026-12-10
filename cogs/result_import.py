"""
📸 /result-image — บันทึกผลแข่งจากภาพหน้าจอเกม (ไฟล์เสริม ไม่แตะ /result เดิม)

อัปโหลดภาพสรุปแมตช์ 1-3 รูป (Full Time / Player Ratings) → AI อ่านสกอร์ ชื่อคนยิง แอสซิสต์ MOTM
→ จับคู่ชื่อในเกมกับ "ชื่อในเกม (ign)" ในทำเนียบ → แสดงตัวอย่างให้สตาฟฟ์เช็ก → กดยืนยันแล้วบันทึกด้วยระบบ /result เดิมทุกอย่าง
(ปิดแมตช์ใน /schedule · staff-log · สถิติสโมสร)

ต้องมี ANTHROPIC_API_KEY ใน .env (เรียก Claude อ่านภาพ · มีค่าใช้จ่ายตามการใช้งาน) · ไม่ต้องลง library เพิ่ม
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from cogs.results import TYPE_CHOICES
from utils.guild import lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.theme import Color, err, make_embed, trunc

log = logging.getLogger("clubbot.resultimg")

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
MAX_IMAGE_BYTES = 5 * 1024 * 1024

PROMPT = """These are screenshots of a football game's end-of-match screens (Full Time summary and/or Player Ratings).
Read them and reply with ONE JSON object only, no prose, in exactly this shape:
{"teams":{"blue":{"name":"...","score":0},"red":{"name":"...","score":0}},
 "players":[{"name":"...","team":"blue|red","goals":0,"assists":0,"rating":0.0,"potm":false}],
 "stats":{"shots_on_target":[0,0],"possession":[0,0],"passes":[0,0],"pass_accuracy":[0,0]}}
Rules: copy player names exactly as written (keep digits like 0/O and case); team is decided by the colour of the
player's avatar background/pitch side and matches the blue/red team bar; "potm" is true only for the player tagged
PLAYER OF THE MATCH; ignore AI Keeper entries; use null for anything you cannot read; stats order is [blue, red]."""


async def read_screens(images: list[tuple[str, bytes]]) -> dict:
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    content = [{"type": "image", "source": {"type": "base64", "media_type": mt,
                                            "data": base64.b64encode(raw).decode()}} for mt, raw in images]
    content.append({"type": "text", "text": PROMPT})
    body = {"model": MODEL, "max_tokens": 1500, "messages": [{"role": "user", "content": content}]}
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as http:
        async with http.post(API_URL, json=body, headers=headers) as resp:
            data = await resp.json(content_type=None)
            if resp.status != 200:
                raise RuntimeError(f"{resp.status}: {(data.get('error') or {}).get('message', data)}")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in the model reply")
    return json.loads(m.group(0))


def _i(v, default=0) -> int:
    try:
        return max(int(v), 0)
    except (TypeError, ValueError):
        return default


class ConfirmView(discord.ui.View):
    def __init__(self, cog: "ResultImport", owner_id: int, payload: dict, lang: str):
        super().__init__(timeout=600)
        self.cog, self.owner_id, self.payload, self.lang = cog, owner_id, payload, lang
        self.confirm.label = tx(lang, "บันทึกผล", "Save result")
        self.cancel.label = tx(lang, "ยกเลิก", "Cancel")

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(tx(self.lang, "ปุ่มนี้สำหรับคนที่สั่งคำสั่ง", "Only the person who ran the command."),
                                                    ephemeral=True)
            return False
        return True

    @discord.ui.button(emoji="✅", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        results = interaction.client.get_cog("Results")
        p = self.payload
        scorers = " ".join(f"<@{u}> x{n}" for u, n in p["goals"].items())
        assists = " ".join(f"<@{u}> x{n}" for u, n in p["assists"].items())
        motm = interaction.guild.get_member(p["motm"]) if p["motm"] else None
        await results.result.callback(
            results, interaction, opponent=p["opponent"], our_score=p["our_score"], their_score=p["their_score"],
            match_type=p["match_type"], scorers=scorers or None, assists=assists or None, motm=motm,
            note=p["note"], keeper=None, language=None)
        try:
            await interaction.message.edit(view=None)
        except discord.HTTPException:
            pass

    @discord.ui.button(emoji="✖️", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content=tx(self.lang, "ยกเลิกแล้ว", "Cancelled."), embed=None, view=None)


class ResultImport(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    def _names(self, guild: discord.Guild) -> dict[str, int]:
        """ชื่อในเกม (ign) จากทำเนียบ → user id"""
        return {r["ign"].strip().casefold(): r["user_id"] for r in self.db.get_roster(guild.id) if r["ign"]}

    @app_commands.command(
        name="result-image",
        description=bi("Log a match result from game screenshots (AI reads them)",
                       "บันทึกผลแข่งจากภาพหน้าจอเกม (AI อ่านให้)"))
    @app_commands.describe(
        image1=bi("Screenshot 1 (e.g. Full Time)", "ภาพที่ 1 (เช่น หน้า Full Time)"),
        match_type=bi("Match type", "ประเภทแมตช์"),
        image2=bi("Screenshot 2 (optional)", "ภาพที่ 2 (ไม่บังคับ)"),
        image3=bi("Screenshot 3 (optional)", "ภาพที่ 3 (ไม่บังคับ)"),
        our_team=bi("Our team name as shown in the game (blank = guess from roster IGNs)",
                    "ชื่อทีมเราตามที่ขึ้นในเกม (ว่าง = เดาจากชื่อในเกมของทำเนียบ)"))
    @app_commands.choices(match_type=TYPE_CHOICES)
    @lang_option
    @staff_only()
    async def result_image(self, interaction: discord.Interaction, image1: discord.Attachment,
                           match_type: app_commands.Choice[str], image2: discord.Attachment | None = None,
                           image3: discord.Attachment | None = None, our_team: str | None = None,
                           language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        if not os.getenv("ANTHROPIC_API_KEY", "").strip():
            return await send(interaction, embed=err(tx(
                lang, "ยังไม่ได้ตั้ง `ANTHROPIC_API_KEY` ในไฟล์ .env — คำสั่งนี้ต้องใช้ AI อ่านภาพ (ถ้าไม่ใช้ ให้บันทึกด้วย /result ตามเดิม)",
                "`ANTHROPIC_API_KEY` isn't set in .env — this command needs AI to read images (otherwise use /result as usual).")))
        files = [a for a in (image1, image2, image3) if a]
        for a in files:
            if not (a.content_type or "").startswith("image/") or a.size > MAX_IMAGE_BYTES:
                return await send(interaction, embed=err(tx(
                    lang, f"`{trunc(a.filename, 40)}` ต้องเป็นรูปภาพขนาดไม่เกิน 5 MB", f"`{trunc(a.filename, 40)}` must be an image under 5 MB")))
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            raw = [((a.content_type or "image/png").split(";")[0], await a.read()) for a in files]
            data = await asyncio.wait_for(read_screens(raw), timeout=100)
        except Exception as e:
            log.warning("result-image failed: %s", e)
            return await send(interaction, embed=err(tx(
                lang, f"อ่านภาพไม่สำเร็จ ({trunc(str(e), 150)}) — ลองใหม่ หรือบันทึกด้วย /result",
                f"Couldn't read the images ({trunc(str(e), 150)}) — try again or use /result.")))

        try:
            teams = data["teams"]
            sides = {c: (str(teams[c]["name"] or c).strip(), _i(teams[c]["score"])) for c in ("blue", "red")}
            players = [p for p in data.get("players", []) if p.get("name") and p.get("team") in ("blue", "red")]
        except (KeyError, TypeError):
            return await send(interaction, embed=err(tx(lang, "อ่านสกอร์ไม่ออก — ใช้ภาพ Full Time ที่เห็นสกอร์ชัดๆ",
                                                         "Couldn't read the score — include the Full Time screen.")))

        names = self._names(interaction.guild)
        ours = None
        if our_team:
            q = our_team.strip().casefold()
            ours = next((c for c, (n, _) in sides.items() if q in n.casefold() or n.casefold() in q), None)
        if ours is None:
            hits = {c: sum(1 for p in players if p["team"] == c and str(p["name"]).strip().casefold() in names)
                    for c in ("blue", "red")}
            if hits["blue"] != hits["red"]:
                ours = max(hits, key=hits.get)
        if ours is None:
            return await send(interaction, embed=err(tx(
                lang, f"เดาไม่ได้ว่าทีมไหนคือทีมเรา — ใส่ `our_team` เป็น **{sides['blue'][0]}** หรือ **{sides['red'][0]}** "
                      "(หรือตั้งชื่อในเกมของนักเตะด้วย /roster-set ign:)",
                f"Couldn't tell which team is ours — set `our_team` to **{sides['blue'][0]}** or **{sides['red'][0]}** "
                "(or set players' in-game names with /roster-set ign:).")))
        theirs = "red" if ours == "blue" else "blue"
        our_name, our_score = sides[ours]
        opp_name, their_score = sides[theirs]

        goals: dict[int, int] = {}
        assists: dict[int, int] = {}
        motm = None
        unmapped: list[str] = []
        for p in (p for p in players if p["team"] == ours):
            uid = names.get(str(p["name"]).strip().casefold())
            g, a = _i(p.get("goals")), _i(p.get("assists"))
            if uid is None:
                if g or a or p.get("potm"):
                    unmapped.append(f"{p['name']} ({g}G {a}A)")
                continue
            if g:
                goals[uid] = g
            if a:
                assists[uid] = a
            if p.get("potm"):
                motm = uid

        warn = []
        if sum(goals.values()) > our_score:
            warn.append(tx(lang, "ประตูรวมของคนยิงมากกว่าสกอร์ทีม", "Listed goals exceed the team score"))
        if unmapped:
            warn.append(tx(lang, "ชื่อที่จับคู่ไม่ได้ (ไม่ถูกนับ): ", "Unmatched names (not counted): ") + ", ".join(unmapped))
        st = data.get("stats") or {}
        idx = 0 if ours == "blue" else 1

        def pair(k):
            v = st.get(k)
            return f"{v[idx]}–{v[1 - idx]}" if isinstance(v, list) and len(v) == 2 and None not in v else None

        bits = [f"{lbl} {pair(k)}" for lbl, k in (("Shots on target", "shots_on_target"), ("Possession %", "possession"),
                                                  ("Passes", "passes"), ("Pass acc. %", "pass_accuracy")) if pair(k)]
        note = ("📸 " + " · ".join(bits)) if bits else None

        payload = {"opponent": trunc(opp_name, 60), "our_score": our_score, "their_score": their_score,
                   "match_type": match_type, "goals": goals, "assists": assists, "motm": motm, "note": note}
        embed = make_embed(
            interaction.guild, "RESULT IMPORT", color=Color.GOLD,
            title=tx(lang, "📸  ตรวจผลที่ AI อ่านได้", "📸  Check what the AI read"),
            description=f"**{our_name}**  {our_score} – {their_score}  **{opp_name}**\n{match_type.name}")
        embed.add_field(name=tx(lang, "⚽ คนยิง", "⚽ Scorers"),
                        value="\n".join(f"<@{u}> × {n}" for u, n in goals.items()) or "—", inline=True)
        embed.add_field(name=tx(lang, "🅰️ แอสซิสต์", "🅰️ Assists"),
                        value="\n".join(f"<@{u}> × {n}" for u, n in assists.items()) or "—", inline=True)
        embed.add_field(name="🏅 MOTM", value=f"<@{motm}>" if motm else "—", inline=True)
        if note:
            embed.add_field(name=tx(lang, "📊 สถิติแมตช์ (บันทึกลงหมายเหตุ)", "📊 Match stats (saved in the note)"),
                            value=trunc(note, 400), inline=False)
        if warn:
            embed.add_field(name="⚠️", value="\n".join(warn), inline=False)
        embed.set_footer(text=tx(lang, "AI อาจอ่านผิด — เช็กให้ตรงก่อนกดบันทึก", "AI can misread — verify before saving"))
        await interaction.followup.send(embed=embed, view=ConfirmView(self, interaction.user.id, payload, lang),
                                        ephemeral=True)


async def setup(bot):
    await bot.add_cog(ResultImport(bot))
