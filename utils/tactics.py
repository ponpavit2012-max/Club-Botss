"""
🧠 ตรรกะแผนการเล่น/จัดตัวจริง (ไม่พึ่ง discord — ทดสอบแยกได้)
Tactics & starting-XI logic (pure Python)
"""
from __future__ import annotations

from dataclasses import dataclass

from utils.i18n import tx
from utils.parsing import Slot, position_category

LINE_TO_GROUP = {"GK": "GK", "DEF": "DEF", "DM": "MID", "MID": "MID", "AM": "MID", "FWD": "FWD"}
LINE_ORDER = ["FWD", "AM", "MID", "DM", "DEF", "GK"]   # บนลงล่างของสนาม


@dataclass
class Player:
    user_id: int
    name: str
    group: str | None = None     # GK / DEF / MID / FWD / None = ไม่ทราบตำแหน่ง
    score: float = 0.0           # ยิ่งสูงยิ่งได้ลงก่อน (ฟอร์ม/ความน่าเชื่อถือ)


def group_of(position: str | None) -> str | None:
    cat = position_category(position)
    return None if cat == "OTHER" else cat


def assign_players(slots: list[Slot], candidates: list[Player]) -> dict[int, Player]:
    """
    จับผู้เล่นลงตำแหน่ง: ให้คนที่ถนัดสายเดียวกันลงก่อน (เรียงตามคะแนนสูง→ต่ำ)
    ที่เหลือเติมช่องว่างนอกสนามเท่านั้น — GK ไม่ถูกเติมด้วยคนที่ไม่ใช่โกล
    คืน {slot.idx: Player}
    """
    pool = sorted(candidates, key=lambda p: -p.score)
    result: dict[int, Player] = {}
    used: set[int] = set()

    for slot in slots:                                   # รอบ 1: ตรงสาย
        group = LINE_TO_GROUP[slot.line]
        for p in pool:
            if p.user_id not in used and p.group == group:
                result[slot.idx] = p
                used.add(p.user_id)
                break
    for slot in slots:                                   # รอบ 2: เติมที่ว่าง (ยกเว้น GK)
        if slot.idx in result or slot.line == "GK":
            continue
        for p in pool:
            if p.user_id not in used and p.group != "GK":
                result[slot.idx] = p
                used.add(p.user_id)
                break
    return result


def formation_rows(slots: list[Slot], assigned: dict[int, Player]) -> list[list[tuple[str, str]]]:
    """แถวของสนามบนลงล่าง: [[(ตำแหน่ง, ชื่อหรือ '')]]"""
    rows = []
    for line in LINE_ORDER:
        row = [(s.position, assigned[s.idx].name if s.idx in assigned else "") for s in slots if s.line == line]
        if row:
            rows.append(row)
    return rows


def describe(formation: str, lang: str = "th") -> tuple[str, list[str]]:
    """คำอธิบายแผนสำเร็จรูป (สร้างจากรูปทรงของแผน — ไม่ใช่ข้อมูลเฉพาะแผน)"""
    parts = [int(x) for x in formation.split("-")]
    defenders, attackers = parts[0], parts[-1]
    mids = sum(parts[1:-1])
    total = sum(parts)

    if defenders >= 3 and attackers <= 1:
        style = tx(lang, "🛡️ เกมรับแน่น สวนกลับ", "🛡️ Compact defence, counter-attack")
    elif attackers >= 3 or defenders <= 1:
        style = tx(lang, "⚔️ เกมรุกสูง กดดันหน้าประตู", "⚔️ High-tempo attack, pressure up front")
    elif mids >= 3:
        style = tx(lang, "⚙️ คุมจังหวะกลางสนาม", "⚙️ Midfield control")
    else:
        style = tx(lang, "⚖️ สมดุล รับ-รุกพอๆ กัน", "⚖️ Balanced between attack and defence")

    tips = [
        tx(lang, f"กองหลัง {defenders} คน — " + ("ยืนลึก ปิดช่องกลาง" if defenders >= 3 else "ดันเกมสูง ระวังบอลทะลุ"),
           f"{defenders} at the back — " + ("sit deep and shut the middle" if defenders >= 3 else "push up, watch for through balls")),
        tx(lang, f"กองหน้า {attackers} คน — " + ("เล่นประสาน ลากแนวรับ" if attackers >= 2 else "ถือบอลรอเพื่อนขึ้นมา"),
           f"{attackers} up front — " + ("link up and stretch the defence" if attackers >= 2 else "hold the ball and wait for support")),
    ]
    if mids:
        tips.append(tx(lang, f"กองกลาง {mids} คน — เชื่อมเกม คอยช่วยทั้งรับและรุก",
                       f"{mids} in midfield — connect play, help both ways"))
    tips.append(tx(lang, f"ผู้เล่นในสนามรวมโกล {total + 1} คน — โกลเปิดเกมสั้น คุมจังหวะ",
                   f"{total + 1}-a-side including the GK — keeper builds short and sets the tempo"))
    return style, tips


def text_pitch(rows: list[list[tuple[str, str]]], width: int = 40, name_len: int = 8) -> str:
    """สนามแบบข้อความ (ใช้เมื่อไม่มี Pillow) — ห่อด้วย ``` ให้แล้ว"""
    out = ["┌" + "─" * width + "┐"]
    for row in rows:
        cells = [f"{pos}:{(name or '—')[:name_len]}" for pos, name in row]
        out.append("│" + "  ".join(cells).center(width) + "│")
        out.append("│" + " " * width + "│")
    out[-1] = "└" + "─" * width + "┘"
    return "```\n" + "\n".join(out) + "\n```"


def attendance_text(rate: float | None, ready: int, noshow: int, lang: str = "th") -> str:
    if not ready:
        return tx(lang, "ยังไม่มีข้อมูล", "no data yet")
    return f"{rate * 100:.0f}% ({ready - noshow}/{ready})"
