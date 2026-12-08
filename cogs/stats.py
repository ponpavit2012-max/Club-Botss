"""
📊 สถิติเชิงลึก — /h2h /league /league-add /league-delete /digest  (Thai / English)

• /h2h        สถิติเจอกับทีมนั้นๆ: ชนะ-เสมอ-แพ้ ประตูได้เสีย ฟอร์ม คนยิงบ่อย
• /league     ตารางคะแนนลีก = ผลของทีมเรา (/result ประเภท Official match) + ผลทีมอื่นที่ใส่ด้วย /league-add
• /digest     สรุปประจำสัปดาห์ (โพสต์อัตโนมัติทุกสัปดาห์ลงห้อง main-team)
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
from utils.guild import can_send, find_channel, guild_lang, lang_option, send, staff_only
from utils.i18n import bi, resolve, tx
from utils.standings import compute_table, render_table
from utils.theme import (MEDALS, Color, club_name, err, form_string, guild_icon, make_embed, match_type, ok,
                         outcome, trunc, ts)

log = logging.getLogger("clubbot.stats")


def team_name(guild: discord.Guild) -> str:
    return config.CLUB_TEAM_NAME or club_name(guild)


def _record(matches) -> tuple[int, int, int, int, int]:
    w = d = l = gf = ga = 0
    for m in matches:
        o = outcome(m["our_score"], m["their_score"])
        w, d, l = w + (o == "W"), d + (o == "D"), l + (o == "L")
        gf += m["our_score"]
        ga += m["their_score"]
    return w, d, l, gf, ga


# ═════════════════════ H2H ═════════════════════
def build_h2h(guild, matches, scorers, lang: str) -> discord.Embed:
    name = matches[0]["opponent"]
    w, d, l, gf, ga = _record(matches)
    n = len(matches)
    best = max(matches, key=lambda m: (m["our_score"] - m["their_score"], m["our_score"]))
    worst = min(matches, key=lambda m: (m["our_score"] - m["their_score"], -m["their_score"]))
    last = matches[0]
    icon, tname = match_type(last["match_type"], lang)
    color = Color.WIN if w > l else Color.LOSS if l > w else Color.DRAW
    embed = make_embed(
        guild, "HEAD TO HEAD", color=color, title=f"⚔️  {club_name(guild)}  vs  {name}",
        description=tx(lang, f"เจอกันมาแล้ว **{n}** นัด", f"**{n}** meeting(s) so far")
        + f"\n# {w}W · {d}D · {l}L")
    embed.add_field(name=tx(lang, "⚽  ประตู", "⚽  Goals"), value=f"```{gf} - {ga}  ({gf - ga:+d})```", inline=True)
    embed.add_field(name=tx(lang, "📈  อัตราชนะ", "📈  Win rate"), value=f"```{w * 100 // n}%```", inline=True)
    embed.add_field(name=tx(lang, "🧤  คลีนชีต", "🧤  Clean sheets"),
                    value=f"```{sum(1 for m in matches if m['their_score'] == 0)}```", inline=True)
    embed.add_field(name=tx(lang, "🔥  ชนะขาดสุด", "🔥  Biggest win"),
                    value=f"{best['our_score']}-{best['their_score']}" if best["our_score"] > best["their_score"] else "—",
                    inline=True)
    embed.add_field(name=tx(lang, "💔  แพ้หนักสุด", "💔  Heaviest loss"),
                    value=f"{worst['our_score']}-{worst['their_score']}" if worst["our_score"] < worst["their_score"] else "—",
                    inline=True)
    embed.add_field(name=tx(lang, "🕘  เจอล่าสุด", "🕘  Last meeting"),
                    value=f"{icon} **{last['our_score']}-{last['their_score']}** · {ts(last['created_at'], 'R')}",
                    inline=True)
    form = [outcome(m["our_score"], m["their_score"]) for m in matches[:5]][::-1]
    embed.add_field(name=tx(lang, "📊  ฟอร์มที่เจอกัน (ล่าสุดอยู่ขวา)", "📊  Form vs them (latest on the right)"),
                    value=form_string(form), inline=False)
    if scorers:
        embed.add_field(name=tx(lang, "🎯  คนที่ยิงใส่ทีมนี้บ่อย", "🎯  Who scores against them"),
                        value="\n".join(f"{MEDALS[i] if i < 3 else '▫️'} <@{r['user_id']}> · **{r['goals']}**"
                                        for i, r in enumerate(scorers)), inline=False)
    if guild_icon(guild):
        embed.set_thumbnail(url=guild_icon(guild))
    return embed


# ═════════════════════ DIGEST ═════════════════════
def build_digest(db, guild: discord.Guild, lang: str, now: int) -> discord.Embed | None:
    """คืน None ถ้าสัปดาห์นี้ไม่มีอะไรเลย (ไม่มีผลแข่ง/ไม่มีแมตช์ถัดไป)"""
    since = now - 7 * 86400
    ms = db.matches_since(guild.id, since)
    upcoming = db.upcoming_fixtures(guild.id, now, limit=3)
    if not ms and not upcoming:
        return None
    embed = make_embed(guild, "WEEKLY DIGEST", color=Color.BRAND,
                       title=tx(lang, "📰  สรุปสโมสรประจำสัปดาห์", "📰  Club weekly digest"),
                       description=tx(lang, f"ตั้งแต่ {ts(since, 'D')} ถึง {ts(now, 'D')}",
                                      f"{ts(since, 'D')} → {ts(now, 'D')}"))
    if ms:
        w, d, l, gf, ga = _record(ms)
        embed.add_field(name=tx(lang, "📊  ผลงานสัปดาห์นี้", "📊  This week"),
                        value=tx(lang, f"{len(ms)} นัด · **{w}** ชนะ **{d}** เสมอ **{l}** แพ้\nประตู {gf}-{ga} · "
                                       f"คลีนชีต {sum(1 for m in ms if m['their_score'] == 0)}",
                                 f"{len(ms)} match(es) · **{w}**W **{d}**D **{l}**L\ngoals {gf}-{ga} · "
                                 f"clean sheets {sum(1 for m in ms if m['their_score'] == 0)}"), inline=False)
        lines = []
        for m in ms[-5:][::-1]:
            icon, _ = match_type(m["match_type"], lang)
            o = outcome(m["our_score"], m["their_score"])
            lines.append(f"{icon} {form_string([o])} **{m['our_score']}-{m['their_score']}** vs {trunc(m['opponent'], 28)}")
        embed.add_field(name=tx(lang, "🧾  ผลล่าสุด", "🧾  Results"), value="\n".join(lines), inline=False)
        stats = db.period_stats(guild.id, since)
        picks = []
        for label, idx in ((tx(lang, "⚽ ดาวซัลโว", "⚽ Top scorer"), 0), (tx(lang, "🅰️ แอสซิสต์", "🅰️ Top assist"), 1),
                           ("🏅 MOTM", 2)):
            best = sorted(((u, v[idx]) for u, v in stats.items() if v[idx]), key=lambda x: -x[1])[:1]
            if best:
                picks.append(f"{label}: <@{best[0][0]}> · **{best[0][1]}**")
        if picks:
            embed.add_field(name=tx(lang, "🔥  เด่นประจำสัปดาห์", "🔥  Stars of the week"),
                            value="\n".join(picks), inline=False)
    else:
        embed.add_field(name=tx(lang, "📊  ผลงานสัปดาห์นี้", "📊  This week"),
                        value=tx(lang, "สัปดาห์นี้ไม่มีแมตช์", "No matches this week"), inline=False)
    if upcoming:
        embed.add_field(
            name=tx(lang, "📅  แมตช์ถัดไป", "📅  Coming up"),
            value="\n".join(f"{('🏆' if f['match_type'] == 'league' else '🎮')} **{trunc(f['opponent'], 28)}** · "
                            f"{ts(f['start_ts'], 'F')} ({ts(f['start_ts'], 'R')})" for f in upcoming), inline=False)
    if guild_icon(guild):
        embed.set_thumbnail(url=guild_icon(guild))
    return embed


# ═════════════════════ COG ═════════════════════
class Stats(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        if config.DIGEST_ENABLED:
            self.weekly.start()

    async def cog_unload(self):
        self.weekly.cancel()

    # ═════════════ /h2h ═════════════
    @app_commands.command(name="h2h", description=bi("Head-to-head record against an opponent", "สถิติเจอกับทีมคู่แข่ง"))
    @app_commands.describe(opponent=bi("Opponent name", "ชื่อทีมคู่แข่ง"))
    @lang_option
    async def h2h(self, interaction: discord.Interaction, opponent: str,
                  language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        matches = self.db.opponent_matches(interaction.guild_id, opponent)
        if not matches:
            return await send(interaction, embed=err(tx(
                lang, f"ยังไม่เคยบันทึกผลแข่งกับ **{trunc(opponent, 40)}** — ลองพิมพ์แล้วเลือกจากรายการ",
                f"No recorded matches against **{trunc(opponent, 40)}** — try picking from the suggestions.")))
        embed = build_h2h(interaction.guild, matches, self.db.opponent_scorers(interaction.guild_id, opponent), lang)
        await send(interaction, embed=embed, ephemeral=False)

    @h2h.autocomplete("opponent")
    async def _opp_ac(self, interaction: discord.Interaction, current: str):
        return [app_commands.Choice(name=trunc(n, 100), value=trunc(n, 100))
                for n in self.db.opponent_names(interaction.guild_id, current.strip(), 25)]

    # ═════════════ /league ═════════════
    def _league_rows(self, guild: discord.Guild):
        me = team_name(guild)
        games = [(g["home"], g["away"], g["home_score"], g["away_score"]) for g in self.db.league_games(guild.id)]
        for m in self.db.matches(guild.id):
            if m["match_type"] == "league":
                games.append((me, m["opponent"], m["our_score"], m["their_score"]))
        return compute_table(games), me

    @app_commands.command(name="league", description=bi("League standings table", "ตารางคะแนนลีก"))
    @lang_option
    async def league(self, interaction: discord.Interaction, language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        guild = interaction.guild
        rows, me = self._league_rows(guild)
        if not rows:
            return await send(interaction, embed=err(tx(
                lang, "ยังไม่มีผลลีก — บันทึกผลทีมเราด้วย /result (ประเภท Official match) และผลทีมอื่นด้วย /league-add",
                "No league results yet — log ours with /result (Official match) and other teams' with /league-add.")))
        embed = make_embed(guild, "LEAGUE TABLE", color=Color.GOLD, title=tx(lang, "🏆  ตารางคะแนนลีก", "🏆  League table"),
                           description=render_table(rows[:25], highlight=me))
        mine = next((i for i, r in enumerate(rows, 1) if r.team.lower() == me.lower()), None)
        if mine:
            r = rows[mine - 1]
            embed.add_field(name=tx(lang, "📍  ทีมเรา", "📍  Us"),
                            value=tx(lang, f"อันดับ **{mine}** · {r.points} แต้ม · ได้เสีย {r.gf}-{r.ga}",
                                     f"**#{mine}** · {r.points} pts · goals {r.gf}-{r.ga}"), inline=False)
        manual = self.db.league_games(guild.id)[-5:][::-1]
        if manual:
            embed.add_field(name=tx(lang, "🧾  ผลทีมอื่นที่ใส่ไว้ล่าสุด", "🧾  Latest manual results"),
                            value="\n".join(f"`#{g['id']}` {trunc(g['home'], 16)} **{g['home_score']}-{g['away_score']}** "
                                            f"{trunc(g['away'], 16)}" for g in manual), inline=False)
        embed.set_footer(text=tx(lang, "ชนะ 3 · เสมอ 1 · แพ้ 0 — ผลทีมเราดึงจาก /result ให้เอง",
                                 "Win 3 · draw 1 · loss 0 — our results come straight from /result"))
        await send(interaction, embed=embed, ephemeral=False)

    @app_commands.command(name="league-add", description=bi("Add another league game to the table", "เพิ่มผลแข่งของทีมอื่นเข้าตารางลีก"))
    @app_commands.describe(home=bi("Home team", "ทีมเหย้า"), home_score=bi("Home goals", "ประตูทีมเหย้า"),
                           away_score=bi("Away goals", "ประตูทีมเยือน"), away=bi("Away team", "ทีมเยือน"))
    @lang_option
    @staff_only()
    async def league_add(self, interaction: discord.Interaction, home: str, home_score: app_commands.Range[int, 0, 99],
                         away_score: app_commands.Range[int, 0, 99], away: str,
                         language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        home, away = home.strip(), away.strip()
        me = team_name(interaction.guild).lower()
        if not home or not away or home.lower() == away.lower():
            return await send(interaction, embed=err(tx(lang, "ใส่ชื่อทีมให้ครบและต้องไม่ซ้ำกัน", "Enter two different team names.")))
        if me in (home.lower(), away.lower()):
            return await send(interaction, embed=err(tx(
                lang, "ผลของทีมเราให้บันทึกด้วย /result (ประเภท Official match) จะได้ไม่นับซ้ำ",
                "Log our own games with /result (Official match) so they aren't counted twice.")))
        gid = self.db.add_league_game(interaction.guild_id, trunc(home, 40), trunc(away, 40), home_score, away_score,
                                      interaction.user.id)
        await send(interaction, embed=ok(tx(lang, f"เพิ่มผล `#{gid}` {home} {home_score}-{away_score} {away} แล้ว",
                                            f"Added `#{gid}` {home} {home_score}-{away_score} {away}.")))

    @league_add.autocomplete("home")
    @league_add.autocomplete("away")
    async def _team_ac(self, interaction: discord.Interaction, current: str):
        names: dict[str, str] = {}
        for g in self.db.league_games(interaction.guild_id):
            names.setdefault(g["home"].lower(), g["home"])
            names.setdefault(g["away"].lower(), g["away"])
        cur = current.strip().lower()
        return [app_commands.Choice(name=trunc(n, 100), value=trunc(n, 100))
                for k, n in names.items() if cur in k][:25]

    @app_commands.command(name="league-delete", description=bi("Delete a manual league result", "ลบผลลีกที่ใส่ด้วย /league-add"))
    @app_commands.describe(game=bi("Pick the game to delete", "เลือกผลที่จะลบ"))
    @lang_option
    @staff_only()
    async def league_delete(self, interaction: discord.Interaction, game: int,
                            language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        if self.db.delete_league_game(interaction.guild_id, game):
            await send(interaction, embed=ok(tx(lang, f"ลบผล `#{game}` แล้ว", f"Deleted game `#{game}`.")))
        else:
            await send(interaction, embed=err(tx(lang, f"ไม่พบผล #{game}", f"Game #{game} not found.")))

    @league_delete.autocomplete("game")
    async def _game_ac(self, interaction: discord.Interaction, current: str):
        out = []
        for g in self.db.league_games(interaction.guild_id)[::-1]:
            label = f"#{g['id']} {g['home']} {g['home_score']}-{g['away_score']} {g['away']}"
            if current.strip().lstrip("#").lower() in label.lower():
                out.append(app_commands.Choice(name=trunc(label, 100), value=g["id"]))
        return out[:25]

    # ═════════════ /digest ═════════════
    @app_commands.command(name="digest", description=bi("Weekly club digest (preview or post)", "สรุปสโมสรประจำสัปดาห์ (ดูตัวอย่างหรือโพสต์)"))
    @app_commands.describe(post=bi("Post it to #main-team now?", "โพสต์ลงห้อง main-team เลยไหม (ไม่ติ๊ก = ดูคนเดียว)"))
    @lang_option
    @staff_only()
    async def digest(self, interaction: discord.Interaction, post: bool = False,
                     language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        embed = build_digest(self.db, interaction.guild, lang, int(time.time()))
        if embed is None:
            return await send(interaction, embed=err(tx(lang, "สัปดาห์นี้ยังไม่มีผลแข่งหรือตารางแข่งให้สรุป",
                                                         "Nothing to summarise yet — no results or fixtures this week.")))
        if not post:
            return await send(interaction, embed=embed)
        channel = find_channel(interaction.guild, "main_team")
        if not can_send(channel, interaction.guild.me):
            channel = interaction.channel
        msg = await channel.send(embed=embed)
        await send(interaction, embed=ok(tx(lang, f"โพสต์แล้ว → {msg.jump_url}", f"Posted → {msg.jump_url}")))

    @tasks.loop(minutes=10)
    async def weekly(self):
        local = datetime.now(config.TZ)
        if local.weekday() != config.DIGEST_WEEKDAY or local.hour < config.DIGEST_HOUR:
            return
        key = local.strftime("%G-W%V")
        for gid in self.db.known_guilds():
            guild = self.bot.get_guild(gid)
            if guild is None or self.db.get_kv(gid, "digest_last") == key:
                continue
            self.db.set_kv(gid, "digest_last", key)                      # ทำเครื่องหมายก่อน กันโพสต์ซ้ำ
            try:
                embed = build_digest(self.db, guild, guild_lang(self.db, guild), int(time.time()))
                channel = find_channel(guild, "main_team")
                if embed and can_send(channel, guild.me):
                    await channel.send(embed=embed)
            except Exception:
                log.exception("weekly digest failed for guild %s", gid)

    @weekly.before_loop
    async def _before(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Stats(bot))
