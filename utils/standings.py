"""
🏆 คำนวณตารางคะแนนลีก (ไม่พึ่ง discord — ทดสอบแยกได้)
League table maths (pure Python): win 3 · draw 1 · loss 0 → points, goal difference, goals for, name.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Row:
    team: str
    played: int = 0
    won: int = 0
    drawn: int = 0
    lost: int = 0
    gf: int = 0
    ga: int = 0

    @property
    def gd(self) -> int:
        return self.gf - self.ga

    @property
    def points(self) -> int:
        return self.won * 3 + self.drawn


def compute_table(games: list[tuple[str, str, int, int]]) -> list[Row]:
    """games = [(เจ้าบ้าน, ทีมเยือน, ประตูเจ้าบ้าน, ประตูเยือน)] → เรียงอันดับแล้ว (ชื่อทีมไม่สนตัวพิมพ์)"""
    rows: dict[str, Row] = {}

    def row(name: str) -> Row:
        key = name.strip().lower()
        if key not in rows:
            rows[key] = Row(name.strip())
        return rows[key]

    for home, away, hs, as_ in games:
        h, a = row(home), row(away)
        h.played += 1
        a.played += 1
        h.gf += hs
        h.ga += as_
        a.gf += as_
        a.ga += hs
        if hs > as_:
            h.won += 1
            a.lost += 1
        elif hs < as_:
            a.won += 1
            h.lost += 1
        else:
            h.drawn += 1
            a.drawn += 1
    return sorted(rows.values(), key=lambda r: (-r.points, -r.gd, -r.gf, r.team.lower()))


def render_table(rows: list[Row], highlight: str = "", name_len: int = 11) -> str:
    """ตารางข้อความแบบ monospace (ห่อ ``` ให้แล้ว) · highlight = ชื่อทีมเราจะมี ▶ นำหน้า"""
    head = f"{'#':>2} {'Team':<{name_len}} {'P':>2} {'W':>2} {'D':>2} {'L':>2} {'GD':>3} {'Pts':>3}"
    out = [head, "─" * len(head)]
    hl = highlight.strip().lower()
    for i, r in enumerate(rows, 1):
        mark = "▶" if hl and r.team.lower() == hl else " "
        name = (r.team[: name_len - 1] + "…") if len(r.team) > name_len else r.team
        out.append(f"{i:>2}{mark}{name:<{name_len}} {r.played:>2} {r.won:>2} {r.drawn:>2} {r.lost:>2} "
                   f"{r.gd:>+3} {r.points:>3}")
    return "```\n" + "\n".join(out) + "\n```"
