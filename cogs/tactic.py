"""
🧠 /tactic — แผนการเล่นสำเร็จรูป + รายชื่อตัวจริง ส่งลงห้อง tactics (Tactic board, Thai / English)
ตัวจริงมาจาก: คนที่กดพร้อมในแมตช์ถัดไป → ไลน์อัพล่าสุด → ทำเนียบนักเตะ (เลือกเองได้) แล้วจัดตามตำแหน่งที่ถนัดและฟอร์มล่าสุด
"""
from __future__ import annotations

import io
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import config
from utils import images
from utils.guild import can_send, find_channel, find_role, lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.parsing import LINE_META, FormationError, parse_formation
from utils.tactics import (LINE_ORDER, LINE_TO_GROUP, Player, assign_players, describe, formation_rows, group_of,
                           text_pitch)
from utils.theme import Color, club_name, err, make_embed, ok, trunc

SOURCES = [
    ("auto",   "🤖 Auto · อัตโนมัติ"),
    ("ready",  "⚽ Ready players of next match · คนที่กดพร้อมแมตช์ถัดไป"),
    ("lineup", "📋 Latest lineup · ไลน์อัพล่าสุด"),
    ("roster", "📜 Squad roster · ทำเนียบนักเตะ"),
    ("empty",  "⬜ Empty board · กระดานเปล่า"),
]
SOURCE_LABEL = {
    "ready":  ("คนที่กดพร้อมแมตช์ถัดไป", "players who pressed Ready for the next match"),
    "lineup": ("ไลน์อัพล่าสุด", "the latest lineup"),
    "roster": ("ทำเนียบนักเตะ", "the squad roster"),
    "empty":  ("กระดานเปล่า", "an empty board"),
}


class Tactic(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    # ── รวบรวมผู้เล่น / gather candidates ──
    def _score_map(self, guild_id: int) -> dict[int, float]:
        form = self.db.recent_form(guild_id, 5)
        att = {a["user_id"]: (a["ready"] - (a["noshow"] or 0)) / a["ready"]
               for a in self.db.attendance(guild_id, int(time.time()))}
        users = set(form) | set(att)
        return {u: form.get(u, 0) + att.get(u, 0.7) * 5 for u in users}

    def _pool(self, guild: discord.Guild, source: str, size: int):
        """→ (list[Player], source ที่ใช้จริง, ข้อมูลแมตช์ถัดไปหรือ None)"""
        scores = self._score_map(guild.id)
        nxt = next(iter(self.db.upcoming_fixtures(guild.id, int(time.time()), limit=1)), None)

        def name_of(uid, fallback):
            m = guild.get_member(uid)
            return (m.display_name if m else None) or fallback or str(uid)

        def from_ready():
            if not nxt:
                return []
            out = []
            for r in self.db.fixture_rsvps(nxt["id"]):
                if r["status"] != "ready":
                    continue
                roster = self.db.get_roster_member(guild.id, r["user_id"])
                out.append(Player(r["user_id"], name_of(r["user_id"], r["user_name"]),
                                  group_of(roster["position"]) if roster else None, scores.get(r["user_id"], 3.5)))
            return out

        def from_lineup():
            lu = self.db.latest_lineup(guild.id, size)
            if not lu:
                return []
            return [Player(s["user_id"], name_of(s["user_id"], s["user_name"]), LINE_TO_GROUP[s["line"]],
                           scores.get(s["user_id"], 3.5))
                    for s in self.db.get_slots(lu["id"]) if s["user_id"]]

        def from_roster():
            out = []
            for r in self.db.get_roster(guild.id):
                out.append(Player(r["user_id"], name_of(r["user_id"], r["ign"] or (f"#{r['number']}" if r["number"] else None)),
                                  group_of(r["position"]), scores.get(r["user_id"], 3.5)))
            return out

        getters = {"ready": from_ready, "lineup": from_lineup, "roster": from_roster, "empty": lambda: []}
        order = ["ready", "lineup", "roster"] if source == "auto" else [source]
        for key in order:
            players = getters[key]()
            if players:
                return players, key, nxt
        return [], ("empty" if source in ("auto", "empty") else source), nxt

    @app_commands.command(
        name="tactic",
        description=bi("Post a preset formation + starting XI to the tactics room", "ส่งแผนการเล่นสำเร็จรูป + ตัวจริง ลงห้อง tactics"))
    @app_commands.describe(
        formation=bi("e.g. 2-2, 3-2-1 (blank = default for the size)", "แผน เช่น 2-2, 3-2-1 (ว่าง = ค่าเริ่มต้นของโหมด)"),
        size=bi("Players incl. GK: 4, 5 or 7 (blank = auto)", "จำนวนคนรวมโกล 4, 5 หรือ 7 (ว่าง = อัตโนมัติ)"),
        source=bi("Where the starters come from", "ตัวจริงมาจากไหน"),
        title=bi("Heading, e.g. Plan vs Tigers (optional)", "หัวข้อ เช่น แผนรับ Tigers (ไม่บังคับ)"),
        ping=bi("Ping Main Team Players?", "แท็กยศ Main Team Players ไหม"))
    @app_commands.choices(
        size=[app_commands.Choice(name=f"{n} คน รวมโกล · {n}-a-side", value=n) for n in config.LINEUP_SIZES],
        source=[app_commands.Choice(name=label, value=key) for key, label in SOURCES])
    @lang_option
    @staff_only()
    async def tactic(self, interaction: discord.Interaction, formation: str | None = None,
                     size: Optional[app_commands.Choice[int]] = None,
                     source: Optional[app_commands.Choice[str]] = None, title: str | None = None,
                     ping: bool = False, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        guild = interaction.guild
        want = source.value if source else "auto"

        # ขนาดทีม / team size
        n = size.value if size else None
        if n is None and formation:
            try:
                n = sum(int(x) for x in formation.replace(" ", "").split("-")) + 1
            except ValueError:
                n = None
        nxt = next(iter(self.db.upcoming_fixtures(guild.id, int(time.time()), limit=1)), None)
        if n not in config.LINEUP_SIZES:
            mode_n = int((nxt["mode"] or "0v0").split("v")[0]) if nxt and nxt["mode"] else None
            lu = self.db.latest_lineup(guild.id)
            n = mode_n if mode_n in config.LINEUP_SIZES else (len(self.db.get_slots(lu["id"])) if lu else 7)
            n = n if n in config.LINEUP_SIZES else 7
        try:
            formation, slots = parse_formation(formation or (nxt["formation"] if nxt and nxt["formation"] and
                                                             sum(int(x) for x in nxt["formation"].split("-")) + 1 == n
                                                             else config.DEFAULT_FORMATION[n]), n, lang)
        except FormationError as e:
            return await send(interaction, embed=err(str(e)))

        await interaction.response.defer(ephemeral=True, thinking=True)
        pool, used, nxt = self._pool(guild, want, n)
        assigned = assign_players(slots, pool)
        rows = formation_rows(slots, assigned)
        style, tips = describe(formation, lang)

        heading = title or tx(lang, f"แผน {formation}", f"Formation {formation}")
        embed = make_embed(guild, "TACTICS", color=Color.BRAND, title=f"🧠  {heading}",
                           description=f"**{style}**\n" + "\n".join(f"• {t}" for t in tips))
        for line in LINE_ORDER:
            sl = [s for s in slots if s.line == line]
            if not sl:
                continue
            emoji, th_n, en_n = LINE_META[line]
            embed.add_field(
                name=f"{emoji}  {tx(lang, th_n, en_n)}",
                value="\n".join(f"`{s.position:<3}` " + (f"<@{assigned[s.idx].user_id}>" if s.idx in assigned
                                                          else f"*{tx(lang, 'ว่าง', 'open')}*") for s in sl),
                inline=True)
        empty = len(slots) - len(assigned)
        th_src, en_src = SOURCE_LABEL[used]
        note = tx(lang, f"ตัวจริงจาก: {th_src}", f"Starters from: {en_src}")
        if empty and used != "empty":
            note += tx(lang, f" · ยังขาด {empty} ตำแหน่ง", f" · {empty} spot(s) still open")
        elif used == "empty" and want not in ("empty",):
            note += tx(lang, " (ยังไม่มีข้อมูลผู้เล่น — ให้นักเตะกดพร้อมใน /schedule หรือจองไลน์อัพก่อน)",
                       " (no player data yet — have players press Ready in /schedule or book a lineup first)")
        embed.set_footer(text=note)

        subtitle = f"vs {nxt['opponent']}" if nxt and used == "ready" else tx(lang, f"{n} คน รวมโกล", f"{n}-a-side")
        png = images.pitch_image(club_name(guild), formation, rows, trunc(title, 50) if title else subtitle)
        kwargs = {}
        if png:
            embed.set_image(url="attachment://tactic.png")
            kwargs["file"] = discord.File(io.BytesIO(png), filename="tactic.png")
        else:  # ไม่มี Pillow → สนามแบบข้อความ / no Pillow → text pitch
            embed.description += "\n" + text_pitch(rows)

        channel = find_channel(guild, "tactics")
        if not can_send(channel, guild.me):
            channel = interaction.channel
        role = find_role(guild, "main_team") if ping else None
        msg = await channel.send(content=role.mention if role else None, embed=embed,
                                 allowed_mentions=discord.AllowedMentions(roles=True), **kwargs)
        await send(interaction, embed=ok(tx(lang, f"ส่งแผน **{formation}** แล้ว → {msg.jump_url}",
                                            f"Posted formation **{formation}** → {msg.jump_url}")))

    @tactic.autocomplete("formation")
    async def _formation_ac(self, interaction: discord.Interaction, current: str):
        try:
            picked = int(getattr(getattr(interaction.namespace, "size", None), "value", None) or interaction.namespace.size)
        except (TypeError, ValueError, AttributeError):
            picked = None
        sizes = [picked] if picked in config.LINEUP_FORMATIONS else list(config.LINEUP_FORMATIONS)
        return [app_commands.Choice(name=f"⚽ {f}  ({n})", value=f)
                for n in sizes for f in config.LINEUP_FORMATIONS[n] if current.strip() in f][:25]


async def setup(bot):
    await bot.add_cog(Tactic(bot))
