"""
🏅 โหวต MOTM ประจำเดือน — /motm-vote  (Man of the Month poll, Thai / English)

ผู้เข้าชิง = คนที่มีผลงานสูงสุดในช่วงที่เลือก (ประตู×3 + แอสซิสต์×2 + MOTM×3) หรือแท็กเองก็ได้
เมนูเลือกใช้ต่อได้แม้บอทรีสตาร์ท · 1 คน 1 โหวต (เปลี่ยนใจได้จนกว่าจะปิด) · โหวตตัวเองไม่ได้ · เห็นเฉพาะจำนวนโหวต
หมดเวลา/สตาฟฟ์กดปิด → ประกาศผู้ชนะพร้อมการ์ดนักเตะ
"""
from __future__ import annotations

import logging
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from utils import cardbuild
from utils.guild import (can_send, find_channel, find_role, guild_lang, is_staff, lang_option, log_event, send,
                         staff_only)
from utils.i18n import bi, norm, resolve, tx
from utils.parsing import parse_contributions
from utils.theme import MEDALS, Color, bar, club_name, err, make_embed, ok, trunc, ts

log = logging.getLogger("clubbot.vote")
MAX_CANDIDATES = 15


def _lang(poll) -> str:
    return norm(poll["lang"])


# ═════════════════════ หน้าตา / Look ═════════════════════
def build_embed(guild: discord.Guild, poll, candidates: list[int], counts: dict[int, int],
                winners: list[int] | None = None) -> discord.Embed:
    lang = _lang(poll)
    closed = bool(poll["closed"])
    total = sum(counts.values())
    top = max(counts.values(), default=0)
    lines = []
    ranked = sorted(candidates, key=lambda u: -counts.get(u, 0))
    for i, uid in enumerate(ranked):
        n = counts.get(uid, 0)
        medal = MEDALS[i] if i < len(MEDALS) and n and n == top and not closed else "▫️"
        if closed and winners and uid in winners:
            medal = "🏆"
        lines.append(f"{medal} <@{uid}>  `{bar(n, max(top, 1), 8)}`  **{n}**")
    status = (tx(lang, "🔒 **ปิดโหวตแล้ว**", "🔒 **Voting closed**") if closed else
              tx(lang, f"🟢 เปิดโหวตถึง {ts(poll['end_ts'], 'F')} ({ts(poll['end_ts'], 'R')})",
                 f"🟢 Open until {ts(poll['end_ts'], 'F')} ({ts(poll['end_ts'], 'R')})"))
    embed = make_embed(
        guild, "PLAYER OF THE MONTH", color=Color.GOLD if closed else Color.BRAND,
        title=f"🏅  {poll['title']}",
        description=f"{status}\n" + tx(lang, "เลือกจากเมนูด้านล่าง · 1 คน 1 โหวต · โหวตตัวเองไม่ได้",
                                       "Pick from the menu below · one vote each · no voting for yourself")
        + "\n\n" + "\n".join(lines))
    embed.set_footer(text=tx(lang, f"โหวตแล้ว {total} คน · โหวต #{poll['id']}", f"{total} vote(s) · poll #{poll['id']}"))
    return embed


def _options(guild: discord.Guild, candidates: list[int], stats: dict, lang: str) -> list[discord.SelectOption]:
    out = []
    for uid in candidates[:25]:
        m = guild.get_member(uid)
        g, a, mo = stats.get(uid, (0, 0, 0))
        out.append(discord.SelectOption(label=trunc(m.display_name if m else str(uid), 100), value=str(uid),
                                        description=trunc(tx(lang, f"{g} ประตู · {a} แอสซิสต์ · {mo} MOTM",
                                                             f"{g} goals · {a} assists · {mo} MOTM"), 100)))
    return out


# ═════════════════════ ส่วนประกอบ / Components ═════════════════════
class VoteSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"motm:(?P<pid>\d+):pick"):
    def __init__(self, pid: int, options: list[discord.SelectOption], lang: str = "th"):
        super().__init__(discord.ui.Select(
            placeholder=tx(lang, "🗳️ เลือกนักเตะที่คุณโหวต", "🗳️ Choose who you vote for"),
            options=options or [discord.SelectOption(label="—", value="0")],
            min_values=1, max_values=1, custom_id=f"motm:{pid}:pick"))
        self.pid = pid

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(int(match["pid"]), list(getattr(item, "options", []) or []))

    async def callback(self, interaction: discord.Interaction):
        values = (interaction.data or {}).get("values") or []
        cog: Vote = interaction.client.get_cog("Vote")
        await cog.handle_vote(interaction, self.pid, values[0] if values else "")


class VoteClose(discord.ui.DynamicItem[discord.ui.Button], template=r"motm:(?P<pid>\d+):close"):
    def __init__(self, pid: int, lang: str = "th"):
        super().__init__(discord.ui.Button(label=tx(lang, "ปิดโหวต (สตาฟฟ์)", "Close vote (staff)"), emoji="🔒",
                                           style=discord.ButtonStyle.secondary, custom_id=f"motm:{pid}:close"))
        self.pid = pid

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(int(match["pid"]))

    async def callback(self, interaction: discord.Interaction):
        cog: Vote = interaction.client.get_cog("Vote")
        await cog.handle_close(interaction, self.pid)


def build_view(pid: int, options: list[discord.SelectOption], lang: str) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(VoteSelect(pid, options, lang))
    view.add_item(VoteClose(pid, lang))
    return view


# ═════════════════════ COG ═════════════════════
class Vote(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.bot.add_dynamic_items(VoteSelect, VoteClose)
        self.closer.start()

    async def cog_unload(self):
        self.bot.remove_dynamic_items(VoteSelect, VoteClose)
        self.closer.cancel()

    # ── เลือกผู้เข้าชิง ──
    def pick_candidates(self, guild: discord.Guild, days: int) -> tuple[list[int], dict]:
        since = int(time.time()) - days * 86400
        stats = self.db.period_stats(guild.id, since)
        ranked = sorted(stats, key=lambda u: -(stats[u][0] * 3 + stats[u][1] * 2 + stats[u][2] * 3))
        ranked = [u for u in ranked if (m := guild.get_member(u)) and not m.bot]
        for r in self.db.get_roster(guild.id):                     # เติมจากทำเนียบถ้าคนเข้าชิงน้อย
            if len(ranked) >= 10:
                break
            m = guild.get_member(r["user_id"])
            if m and not m.bot and r["user_id"] not in ranked:
                ranked.append(r["user_id"])
        return ranked[:10], stats

    @app_commands.command(
        name="motm-vote",
        description=bi("Open a Player of the Month vote", "เปิดโหวตนักเตะยอดเยี่ยมประจำเดือน"))
    @app_commands.describe(
        hours=bi("How long voting stays open (default 48)", "เปิดโหวตกี่ชั่วโมง (ค่าเริ่มต้น 48)"),
        days=bi("Look back this many days for nominees (default 30)", "ดูผลงานย้อนหลังกี่วัน (ค่าเริ่มต้น 30)"),
        title=bi("Heading (optional)", "หัวข้อ (ไม่บังคับ)"),
        nominees=bi("Tag your own nominees instead, e.g. @A @B @C", "แท็กผู้เข้าชิงเอง เช่น @A @B @C (ไม่ใส่ = คัดจากสถิติ)"))
    @lang_option
    @staff_only()
    async def motm_vote(self, interaction: discord.Interaction,
                        hours: app_commands.Range[int, 1, 168] = 48, days: app_commands.Range[int, 7, 120] = 30,
                        title: str | None = None, nominees: str | None = None,
                        language: Optional[app_commands.Choice[str]] = None):
        lang = resolve(self.db, interaction, language)
        guild = interaction.guild
        stats = self.db.period_stats(guild.id, int(time.time()) - days * 86400)
        if nominees:
            tagged, _ = parse_contributions(nominees)
            cands = [u for u in tagged if (m := guild.get_member(u)) and not m.bot][:MAX_CANDIDATES]
        else:
            cands, stats = self.pick_candidates(guild, days)
        if len(cands) < 2:
            return await send(interaction, embed=err(tx(
                lang, "ผู้เข้าชิงไม่พอ (ต้องมีอย่างน้อย 2 คน) — บันทึกผลด้วย /result ก่อน หรือแท็กผู้เข้าชิงเอง",
                "Not enough nominees (need at least 2) — log some results with /result or tag nominees yourself.")))
        await interaction.response.defer(ephemeral=True, thinking=True)

        heading = title or tx(lang, "นักเตะยอดเยี่ยมประจำเดือน", "Player of the Month")
        channel = find_channel(guild, "main_team")
        if not can_send(channel, guild.me):
            channel = interaction.channel
        end_ts = int(time.time()) + hours * 3600
        pid = self.db.add_poll(guild.id, channel.id, trunc(heading, 100), end_ts, interaction.user.id, cands, lang)
        poll = self.db.get_poll(pid)
        view = build_view(pid, _options(guild, cands, stats, lang), lang)
        msg = await channel.send(embed=build_embed(guild, poll, cands, {}), view=view)
        self.db.set_poll_message(pid, msg.id)
        await send(interaction, embed=ok(tx(lang, f"เปิดโหวต #{pid} แล้ว → {msg.jump_url}",
                                            f"Poll #{pid} is open → {msg.jump_url}")))

    # ── ปุ่ม/เมนู ──
    def _can_vote(self, member: discord.Member) -> bool:
        role = find_role(member.guild, "main_team")
        return is_staff(member) or role is None or role in member.roles

    async def handle_vote(self, interaction: discord.Interaction, pid: int, value: str):
        poll = self.db.get_poll(pid)
        lang = _lang(poll) if poll else resolve(self.db, interaction)
        if not poll or poll["closed"] or poll["end_ts"] <= time.time():
            return await send(interaction, embed=err(tx(lang, "โหวตนี้ปิดแล้ว", "This poll is closed.")))
        if not self._can_vote(interaction.user):
            return await send(interaction, embed=err(tx(lang, "เฉพาะสมาชิก Main Team Players โหวตได้",
                                                         "Only Main Team Players can vote.")))
        try:
            cand = int(value)
        except ValueError:
            cand = 0
        if cand not in self.db.poll_candidates(pid):
            return await send(interaction, embed=err(tx(lang, "ไม่พบผู้เข้าชิงคนนี้", "That nominee isn't in this poll.")))
        if cand == interaction.user.id:
            return await send(interaction, embed=err(tx(lang, "โหวตให้ตัวเองไม่ได้นะ 😄", "You can't vote for yourself 😄")))
        self.db.cast_vote(pid, interaction.user.id, cand)
        await send(interaction, embed=ok(tx(lang, f"โหวตให้ <@{cand}> แล้ว (เปลี่ยนใจเลือกใหม่ได้จนกว่าจะปิด)",
                                            f"Vote recorded for <@{cand}> (you can change it until the poll closes).")))
        await self.refresh(interaction.guild, poll)

    async def refresh(self, guild: discord.Guild, poll, winners: list[int] | None = None):
        poll = self.db.get_poll(poll["id"])
        channel = guild.get_channel(poll["channel_id"]) if poll["channel_id"] else None
        if channel is None or not poll["message_id"]:
            return
        cands = self.db.poll_candidates(poll["id"])
        embed = build_embed(guild, poll, cands, self.db.poll_counts(poll["id"]), winners)
        kwargs = {"embed": embed}
        if poll["closed"]:
            kwargs["view"] = None                                # ปิดแล้ว → เอาเมนู/ปุ่มออก
        try:
            await channel.get_partial_message(poll["message_id"]).edit(**kwargs)
        except discord.HTTPException:
            pass

    async def handle_close(self, interaction: discord.Interaction, pid: int):
        poll = self.db.get_poll(pid)
        lang = _lang(poll) if poll else resolve(self.db, interaction)
        if not poll or poll["closed"]:
            return await send(interaction, embed=err(tx(lang, "โหวตนี้ปิดไปแล้ว", "This poll is already closed.")))
        if not (is_staff(interaction.user) or interaction.user.id == poll["created_by"]):
            return await send(interaction, embed=err(tx(lang, "เฉพาะสตาฟฟ์ปิดโหวตได้", "Only staff can close the poll.")))
        await interaction.response.defer(ephemeral=True)
        await self.finish(interaction.guild, pid)
        await send(interaction, embed=ok(tx(lang, "ปิดโหวตและประกาศผลแล้ว", "Poll closed and the result announced.")))

    # ── ปิดโหวต + ประกาศผู้ชนะ ──
    async def finish(self, guild: discord.Guild, pid: int) -> None:
        poll = self.db.get_poll(pid)
        if not poll or poll["closed"]:
            return
        self.db.close_poll(pid)                                  # ปิดก่อน กันประกาศซ้ำ
        poll = self.db.get_poll(pid)
        lang = _lang(poll)
        counts = self.db.poll_counts(pid)
        top = max(counts.values(), default=0)
        winners = [u for u, n in counts.items() if n == top] if top else []
        await self.refresh(guild, poll, winners=winners)

        channel = guild.get_channel(poll["channel_id"]) if poll["channel_id"] else None
        if not isinstance(channel, discord.TextChannel) or not can_send(channel, guild.me):
            return
        if not winners:
            return await channel.send(embed=make_embed(
                guild, "PLAYER OF THE MONTH", color=Color.MUTED, title=f"🏅  {poll['title']}",
                description=tx(lang, "ปิดโหวตแล้ว แต่ไม่มีใครโหวตเลย 😅", "Voting closed, but nobody voted 😅")))
        names = " · ".join(f"<@{u}>" for u in winners)
        embed = make_embed(
            guild, "PLAYER OF THE MONTH", color=Color.GOLD, title=f"🏆  {poll['title']}",
            description=tx(lang, f"ผู้ชนะ: {names}\nด้วยคะแนนโหวต **{top}** เสียง — ขอแสดงความยินดี! 🎉",
                           f"Winner: {names}\nwith **{top}** vote(s) — congratulations! 🎉")
            + (tx(lang, "\n_(คะแนนเท่ากัน ได้ร่วมกัน)_", "\n_(tied — shared award)_") if len(winners) > 1 else ""))
        kwargs = {}
        if len(winners) == 1 and (member := guild.get_member(winners[0])):
            card = await cardbuild.build_card_file(self.db, guild, member, lang)
            if card:
                embed.set_image(url="attachment://card.png")
                kwargs["file"] = card
        await channel.send(content=names, embed=embed, allowed_mentions=discord.AllowedMentions(users=True), **kwargs)
        await log_event(guild, make_embed(guild, "STAFF LOG", color=Color.GOLD,
                                          title=f"🏅 MOTM poll #{pid} closed", description=f"{names} · {top} vote(s)"))

    @tasks.loop(seconds=60)
    async def closer(self):
        for poll in self.db.polls_to_close(int(time.time())):
            guild = self.bot.get_guild(poll["guild_id"])
            if guild is None:
                continue
            try:
                await self.finish(guild, poll["id"])
            except Exception:
                log.exception("closing poll %s failed", poll["id"])

    @closer.before_loop
    async def _before(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Vote(bot))
