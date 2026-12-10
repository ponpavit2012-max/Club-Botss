"""
🖼️ สร้างรูปด้วย Pillow: สนามแผนการเล่น, สกอร์บอร์ดผลแข่ง, การ์ดนักเตะ
Image rendering with Pillow: tactic pitch only.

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
