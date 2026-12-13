from __future__ import annotations

import re


_MENTION_RE = re.compile(r"<@!?([0-9]+)>")


def parse_member_mentions(text: str, guild) -> list:
    members = []
    seen = set()
    for match in _MENTION_RE.finditer(text or ""):
        member = guild.get_member(int(match.group(1)))
        if member and not member.bot and member.id not in seen:
            members.append(member)
            seen.add(member.id)
    tokens = [token for token in _MENTION_RE.sub(" ", text or "").split() if token]
    for token in tokens:
        matches = [member for member in getattr(guild, "members", []) if not member.bot and token.casefold() in {member.name.casefold(), member.display_name.casefold()}]
        if len(matches) == 1 and matches[0].id not in seen:
            members.append(matches[0])
            seen.add(matches[0].id)
    return members
