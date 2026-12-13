from __future__ import annotations

import discord

from utils.i18n import tx


def build_matchday_options(rows, guild_id, lang):
    return [discord.SelectOption(label=f"#{row['id']} · {row['opponent']}", value=str(row['id']), description=tx(lang, "แมตช์ที่ยังเปิด", "Scheduled match")[:100]) for row in rows if row["guild_id"] == guild_id and row["status"] == "scheduled"][:25]


def build_note_options(rows, include_staff_only, lang):
    return [discord.SelectOption(label=f"Note #{row['id']}", value=str(row['id']), description=tx(lang, "โน้ตสตาฟฟ์", "Staff note") if row["visibility"] == "staff" else tx(lang, "โน้ตสาธารณะ", "Public note")) for row in rows if include_staff_only or row["visibility"] == "public"][:25]


class MatchdayPicker(discord.ui.Select):
    def __init__(self, rows, guild_id, lang, callback):
        super().__init__(placeholder=tx(lang, "เลือก Matchday", "Choose a Matchday"), options=build_matchday_options(rows, guild_id, lang))
        self.callback = callback


class NotePicker(discord.ui.Select):
    def __init__(self, rows, include_staff_only, lang, callback):
        super().__init__(placeholder=tx(lang, "เลือกโน้ต", "Choose a note"), options=build_note_options(rows, include_staff_only, lang))
        self.callback = callback


class MemberPicker(discord.ui.UserSelect):
    def __init__(self, *, min_values=2, max_values=4, placeholder_th="เลือกผู้เล่น", placeholder_en="Choose players"):
        super().__init__(min_values=min_values, max_values=max_values, placeholder=placeholder_th)
        self.placeholder_th = placeholder_th
        self.placeholder_en = placeholder_en

    def set_language(self, lang: str):
        self.placeholder = tx(lang, self.placeholder_th, self.placeholder_en)
