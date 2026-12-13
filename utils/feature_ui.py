from __future__ import annotations

import discord

from utils.i18n import tx
from utils.theme import make_embed


def build_feature_embed(
    guild,
    section: str,
    lang: str,
    title: str,
    description: str | None = None,
    *,
    color,
    footer: str | None = None,
) -> discord.Embed:
    embed = make_embed(guild, section, color=color, title=title, description=description)
    if footer:
        embed.set_footer(text=footer)
    return embed


def paginate_text(text: str, limit: int = 3900) -> list[str]:
    if limit < 1:
        raise ValueError("limit must be positive")
    if not text:
        return [""]
    pages: list[str] = []
    current = ""
    for line in text.splitlines():
        candidate = line if not current else f"{current}\n{line}"
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            pages.append(current)
        while len(line) > limit:
            pages.append(line[:limit])
            line = line[limit:]
        current = line
    if current or not pages:
        pages.append(current)
    return pages


def paginate_embed_fields(fields: list[tuple[str, str]], max_fields: int = 25) -> list[list[tuple[str, str]]]:
    if max_fields < 1:
        raise ValueError("max_fields must be positive")
    return [fields[index:index + max_fields] for index in range(0, len(fields), max_fields)] or [[]]


def localized_count(lang: str, count: int, th_label: str, en_label: str) -> str:
    return f"{count} {tx(lang, th_label, en_label)}"
