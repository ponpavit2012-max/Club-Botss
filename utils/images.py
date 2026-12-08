"""
🖼️ สร้างรูปด้วย Pillow: สนามแผนการเล่น, สกอร์บอร์ดผลแข่ง, การ์ดนักเตะ
Image rendering with Pillow: tactic pitch, result scoreboard, player card.

ฟอนต์ไทย: วาง Loma.otf / Loma-Bold.otf ไว้ที่ assets/fonts/ (แถมมาในชุดไฟล์) — ไม่มีก็ใช้ฟอนต์ระบบ
ไม่มี Pillow? ทุกฟังก์ชันคืน None และคำสั่งจะตกกลับไปใช้ embed ล้วน (ไม่พัง)
"""
from __future__ import annotations

import io
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    HAS_PIL = True
except ImportError:  # pragma: no cover
    HAS_PIL = False

ROOT = Path(__file__).resolve().parent.parent
_FONT_DIRS = [ROOT / "assets" / "fonts", Path("/usr/share/fonts/opentype/tlwg"),
              Path("/usr/share/fonts/truetype/tlwg"), Path("/usr/share/fonts/truetype/noto"),
              Path("/usr/share/fonts/truetype/dejavu")]
_FONT_FILES = {False: ["Loma.otf", "Loma.ttf", "NotoSansThai-Regular.ttf", "DejaVuSans.ttf"],
               True: ["Loma-Bold.otf", "Loma-Bold.ttf", "NotoSansThai-Bold.ttf", "DejaVuSans-Bold.ttf"]}
_font_cache: dict = {}


def font(size: int, bold: bool = False):
    key = (size, bold)
    if key not in _font_cache:
        found = None
        for d in _FONT_DIRS:
            for name in _FONT_FILES[bold]:
                if (d / name).exists():
                    try:
                        found = ImageFont.truetype(str(d / name), size)
                        break
                    except OSError:
                        continue
            if found:
                break
        _font_cache[key] = found or ImageFont.load_default()
    return _font_cache[key]


def _fit(draw, text: str, max_w: int, size: int, bold: bool = False, min_size: int = 12):
    """ลดขนาดฟอนต์จนข้อความพอดีความกว้าง"""
    while size > min_size and draw.textlength(text, font=font(size, bold)) > max_w:
        size -= 1
    return font(size, bold)


def _short(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def _png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _hex(c: int) -> tuple[int, int, int]:
    return (c >> 16) & 255, (c >> 8) & 255, c & 255


def _center(draw, xy, text, fnt, fill):
    x, y = xy
    draw.text((x - draw.textlength(text, font=fnt) / 2, y), text, font=fnt, fill=fill)


# ═════════════════════════ สนามแผนการเล่น ═════════════════════════
def pitch_image(club: str, formation: str, rows: list[list[tuple[str, str]]], subtitle: str = "") -> bytes | None:
    """rows = บนลงล่าง [[(ตำแหน่ง, ชื่อ)]] — กองหน้าอยู่บน, GK อยู่ล่าง"""
    if not HAS_PIL:
        return None
    W, H, TOP = 900, 1200, 175
    img = Image.new("RGB", (W, H), (14, 28, 20))
    d = ImageDraw.Draw(img)
    # หญ้าเป็นแถบ
    for i in range(10):
        y0 = TOP + i * (H - TOP) // 10
        d.rectangle([0, y0, W, y0 + (H - TOP) // 10], fill=(30, 110, 50) if i % 2 else (35, 122, 56))
    line = (235, 245, 235)
    m = 50
    d.rectangle([m, TOP + 20, W - m, H - 30], outline=line, width=4)
    d.line([m, (TOP + H) // 2, W - m, (TOP + H) // 2], fill=line, width=4)
    cx, cy = W // 2, (TOP + H) // 2
    d.ellipse([cx - 90, cy - 90, cx + 90, cy + 90], outline=line, width=4)
    for top in (True, False):                       # กรอบเขตโทษ
        y1, y2 = (TOP + 20, TOP + 190) if top else (H - 200, H - 30)
        d.rectangle([W // 2 - 190, y1, W // 2 + 190, y2], outline=line, width=4)
        y3, y4 = (TOP + 20, TOP + 80) if top else (H - 90, H - 30)
        d.rectangle([W // 2 - 90, y3, W // 2 + 90, y4], outline=line, width=4)
    # หัวข้อ
    d.rectangle([0, 0, W, TOP], fill=(10, 20, 14))
    d.text((40, 24), _short(club.upper(), 28), font=font(30, True), fill=(120, 190, 255))
    d.text((40, 54), formation, font=font(60, True), fill=(255, 255, 255))
    if subtitle:
        d.text((40, 134), _short(subtitle, 60), font=font(22), fill=(190, 200, 195))

    # ผู้เล่น
    n = len(rows)
    y_min, y_max = TOP + 110, H - 120
    for i, row in enumerate(rows):
        y = y_min + (y_max - y_min) * i // max(n - 1, 1) if n > 1 else (y_min + y_max) // 2
        for j, (pos, name) in enumerate(row):
            x = (W * (j + 1)) // (len(row) + 1)
            filled = bool(name)
            fill = (37, 99, 235) if filled else (70, 80, 75)
            d.ellipse([x - 40, y - 40, x + 40, y + 40], fill=fill, outline=(255, 255, 255), width=4)
            _center(d, (x, y - 14), pos, _fit(d, pos, 70, 26, True), (255, 255, 255))
            label = _short(name or "—", 11)
            tw = d.textlength(label, font=font(24, True))
            d.rounded_rectangle([x - tw / 2 - 12, y + 48, x + tw / 2 + 12, y + 84],
                                radius=12, fill=(12, 18, 14))
            _center(d, (x, y + 50), label, font(24, True), (255, 255, 255) if filled else (150, 160, 155))
    return _png(img)


# ═════════════════════════ สกอร์บอร์ดผลแข่ง ═════════════════════════
RESULT_COLORS = {"W": 0x22C55E, "D": 0xEAB308, "L": 0xEF4444}


def scoreboard_image(club: str, opponent: str, our: int, their: int, outcome: str, tag: str, date_text: str,
                     scorers: list[tuple[str, int]], assists: list[tuple[str, int]], motm: str | None,
                     keeper: str | None = None) -> bytes | None:
    if not HAS_PIL:
        return None
    W, H = 1100, 560
    accent = _hex(RESULT_COLORS[outcome])
    img = Image.new("RGB", (W, H), (17, 24, 39))
    d = ImageDraw.Draw(img)
    for y in range(H):                                   # ไล่เฉดพื้นหลัง
        t = y / H
        d.line([0, y, W, y], fill=(int(17 + 14 * t), int(24 + 12 * t), int(39 + 20 * t)))
    d.rectangle([0, 0, W, 10], fill=accent)
    d.text((40, 26), _short(tag.upper(), 40), font=font(24, True), fill=accent)
    d.text((W - 40 - d.textlength(date_text, font=font(22)), 28), date_text, font=font(22), fill=(160, 170, 185))
    # ทีม + สกอร์
    cy = 140
    f_name = _fit(d, club, 330, 40, True)
    _center(d, (W * 0.2, cy + 20), _short(club, 22), f_name, (255, 255, 255))
    f_opp = _fit(d, opponent, 330, 40, True)
    _center(d, (W * 0.8, cy + 20), _short(opponent, 22), f_opp, (255, 255, 255))
    score = f"{our}  -  {their}"
    _center(d, (W / 2, cy - 30), score, font(120, True), (255, 255, 255))
    label = {"W": "FULL TIME  •  WIN", "D": "FULL TIME  •  DRAW", "L": "FULL TIME  •  LOSS"}[outcome]
    _center(d, (W / 2, cy + 120), label, font(24, True), accent)
    # รายละเอียด
    d.line([60, 300, W - 60, 300], fill=(55, 65, 81), width=2)
    def block(x, title, items, empty="—"):
        d.text((x, 322), title, font=font(22, True), fill=accent)
        y = 360
        for name, n in (items or [(empty, 0)])[:5]:
            txt = f"{_short(name, 16)}" + (f"  x{n}" if n > 1 else "")
            d.text((x, y), txt, font=font(26), fill=(235, 240, 245))
            y += 36
    block(70, "GOALS", scorers)
    block(420, "ASSISTS", assists)
    d.text((770, 322), "MAN OF THE MATCH", font=font(22, True), fill=accent)
    d.text((770, 360), _short(motm or "—", 16), font=font(30, True), fill=(255, 255, 255))
    if keeper:
        d.text((770, 420), "CLEAN SHEET", font=font(22, True), fill=accent)
        d.text((770, 456), _short(keeper, 16), font=font(28), fill=(235, 240, 245))
    return _png(img)


# ═════════════════════════ การ์ดนักเตะ ═════════════════════════
TIERS = [  # (OVR ขั้นต่ำ, ชื่อ, สีพื้นบน, สีพื้นล่าง, สีตัวอักษร)
    (85, "ICON",   (255, 214, 102), (176, 120, 20),  (55, 35, 5)),
    (75, "GOLD",   (240, 195, 80),  (150, 105, 25),  (60, 40, 8)),
    (62, "SILVER", (215, 222, 232), (115, 128, 148), (30, 38, 52)),
    (0,  "BRONZE", (205, 140, 90),  (110, 66, 36),   (50, 28, 12)),
]


def tier_for(ovr: int):
    return next(t for t in TIERS if ovr >= t[0])


def player_card_image(name: str, number: int | None, position: str, ovr: int,
                      stats: list[tuple[str, int]], club: str, avatar: bytes | None = None) -> bytes | None:
    """stats = [(ป้าย 3 ตัวอักษร, ค่า 0-99)] ×6"""
    if not HAS_PIL:
        return None
    _, tier_name, c1, c2, ink = tier_for(ovr)
    W, H = 640, 900
    img = Image.new("RGB", (W, H), (12, 14, 20))
    d = ImageDraw.Draw(img)
    # ตัวการ์ด: ไล่เฉด + กรอบ
    card = Image.new("RGB", (W, H))
    cd = ImageDraw.Draw(card)
    for y in range(H):
        t = y / H
        cd.line([0, y, W, y], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([20, 20, W - 20, H - 20], radius=60, fill=255)
    img.paste(card, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([34, 34, W - 34, H - 34], radius=50, outline=tuple(min(255, v + 40) for v in c1), width=3)

    # OVR / ตำแหน่ง / เบอร์
    d.text((80, 70), str(ovr), font=font(110, True), fill=ink)
    d.text((86, 190), _short(position.upper() or "PLR", 4), font=font(40, True), fill=ink)
    d.text((86, 242), tier_name, font=font(22, True), fill=ink)
    if number:
        d.text((86, 276), f"#{number}", font=font(34, True), fill=ink)
    # รูปโปรไฟล์
    box = 300
    if avatar:
        try:
            av = Image.open(io.BytesIO(avatar)).convert("RGB")
            av = ImageOps.fit(av, (box, box))
            m = Image.new("L", (box, box), 0)
            ImageDraw.Draw(m).ellipse([0, 0, box, box], fill=255)
            img.paste(av, (W - 80 - box, 80), m)
            d.ellipse([W - 80 - box, 80, W - 80, 80 + box], outline=ink, width=5)
        except Exception:
            avatar = None
    if not avatar:
        d.ellipse([W - 80 - box, 80, W - 80, 80 + box], outline=ink, width=5)
        _center(d, (W - 80 - box / 2, 80 + box / 2 - 60), (name[:1] or "?").upper(), font(120, True), ink)
    # ชื่อ
    d = ImageDraw.Draw(img)
    _center(d, (W / 2, 420), _short(name, 20), _fit(d, name, W - 140, 52, True, 24), ink)
    d.line([90, 495, W - 90, 495], fill=ink, width=3)
    # สถิติ 6 ช่อง
    for i, (label, val) in enumerate(stats[:6]):
        col, row = i % 2, i // 2
        x = 100 + col * 250
        y = 520 + row * 80
        d.text((x, y), str(val), font=font(54, True), fill=ink)
        d.text((x + 90, y + 14), label, font=font(30, True), fill=ink)
    d.line([90, 775, W - 90, 775], fill=ink, width=3)
    _center(d, (W / 2, 800), _short(club.upper(), 26), _fit(d, club.upper(), W - 160, 32, True, 18), ink)
    return _png(img)
