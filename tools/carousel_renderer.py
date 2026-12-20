import io
import os
import re
import zipfile
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageOps


CANVAS_W = 1080
CANVAS_H = 1350

FONT_BOLD_PATH = os.path.join("assets", "fonts", "PlusJakartaSans-Bold.ttf")
FONT_REG_PATH = os.path.join("assets", "fonts", "PlusJakartaSans-Regular.ttf")


def _load_font(path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if os.path.exists(path):
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass
    for fallback in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if os.path.exists(fallback):
            try:
                return ImageFont.truetype(fallback, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _hex_to_rgb(hex_color: str, default: Tuple[int, int, int] = (250, 204, 21)) -> Tuple[int, int, int]:
    cleaned = (hex_color or "").strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return tuple(int(cleaned[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore
        except ValueError:
            pass
    return default


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> List[str]:
    lines: List[str] = []
    for paragraph in (text or "").splitlines():
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            test_line = f"{current} {word}"
            bbox = draw.textbbox((0, 0), test_line, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                current = test_line
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def _create_default_gradient() -> Image.Image:
    base = Image.new("RGB", (CANVAS_W, CANVAS_H), (15, 23, 42))
    draw = ImageDraw.Draw(base)
    top_rgb = (15, 23, 42)
    bot_rgb = (30, 41, 59)
    for y in range(CANVAS_H):
        ratio = y / CANVAS_H
        r = int(top_rgb[0] * (1 - ratio) + bot_rgb[0] * ratio)
        g = int(top_rgb[1] * (1 - ratio) + bot_rgb[1] * ratio)
        b = int(top_rgb[2] * (1 - ratio) + bot_rgb[2] * ratio)
        draw.line([(0, y), (CANVAS_W, y)], fill=(r, g, b))
    return base


def _apply_scrim(image: Image.Image, position: str, darkness: float = 0.78) -> Image.Image:
    overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    max_alpha = int(max(0.3, min(0.95, darkness)) * 255)

    for y in range(CANVAS_H):
        t = y / CANVAS_H
        if position == "top":
            alpha = int(max_alpha * max(0.25, 1.0 - t * 0.95))
        elif position == "bottom":
            alpha = int(max_alpha * max(0.20, (t - 0.1) * 1.15)) if t > 0.1 else int(max_alpha * 0.2)
            alpha = min(max_alpha, alpha)
        else:  # center
            dist = abs(t - 0.5) * 2.0
            alpha = int(max_alpha * (0.92 - 0.25 * dist))
        draw.line([(0, y), (CANVAS_W, y)], fill=(10, 15, 28, alpha))

    combined = Image.alpha_composite(image.convert("RGBA"), overlay)
    return combined.convert("RGB")


def render_carousel_slide(
    headline: str,
    body: str,
    slide_num: int,
    total_slides: int,
    bg_image: Optional[Image.Image] = None,
    handle: str = "@keuanganpekerja",
    accent_hex: str = "#FACC15",
    position: str = "bottom",
    scrim_darkness: float = 0.78,
) -> bytes:
    """Merender 1 slide Carousel Instagram (1080x1350 px) dengan tipografi tajam."""
    if bg_image is not None:
        canvas = ImageOps.fit(bg_image.convert("RGB"), (CANVAS_W, CANVAS_H), method=Image.Resampling.LANCZOS)
    else:
        canvas = _create_default_gradient()

    pos = position if position in ("top", "center", "bottom") else "bottom"
    canvas = _apply_scrim(canvas, position=pos, darkness=scrim_darkness)
    draw = ImageDraw.Draw(canvas)

    accent_rgb = _hex_to_rgb(accent_hex)
    white = (248, 250, 252)
    muted = (203, 213, 225)

    is_cover = slide_num == 1
    is_last = slide_num == total_slides

    font_badge = _load_font(FONT_BOLD_PATH, 28)
    font_head = _load_font(FONT_BOLD_PATH, 66 if is_cover else 54)
    font_body = _load_font(FONT_REG_PATH, 38 if is_cover else 40)
    font_footer = _load_font(FONT_BOLD_PATH, 28)

    pad_x = 84
    max_w = CANVAS_W - (pad_x * 2)

    # Top badge (Slide X / Y)
    badge_text = f"COVER  •  1/{total_slides}" if is_cover else f"SLIDE {slide_num}/{total_slides}"
    b_box = draw.textbbox((0, 0), badge_text, font=font_badge)
    bw = (b_box[2] - b_box[0]) + 44
    bh = (b_box[3] - b_box[1]) + 24
    draw.rounded_rectangle([pad_x, 68, pad_x + bw, 68 + bh], radius=24, fill=accent_rgb)
    draw.text((pad_x + 22, 68 + 10), badge_text, font=font_badge, fill=(15, 23, 42))

    # Wrap headline and body
    head_lines = _wrap_text(draw, headline.strip(), font_head, max_w)
    body_lines = _wrap_text(draw, body.strip(), font_body, max_w)

    head_line_h = int((66 if is_cover else 54) * 1.22)
    body_line_h = int((38 if is_cover else 40) * 1.38)

    total_text_h = (len(head_lines) * head_line_h) + 38 + (len(body_lines) * body_line_h)

    if pos == "top":
        start_y = 180
    elif pos == "center":
        start_y = max(180, (CANVAS_H - total_text_h) // 2)
    else:  # bottom
        start_y = max(180, CANVAS_H - 165 - total_text_h)

    # Draw Headline
    cur_y = start_y
    for line in head_lines:
        draw.text((pad_x, cur_y), line, font=font_head, fill=white)
        cur_y += head_line_h

    # Accent divider bar
    cur_y += 10
    draw.rounded_rectangle([pad_x, cur_y, pad_x + 96, cur_y + 8], radius=4, fill=accent_rgb)
    cur_y += 28

    # Draw Body
    for line in body_lines:
        if line:
            draw.text((pad_x, cur_y), line, font=font_body, fill=muted)
        cur_y += body_line_h

    # Bottom footer
    footer_y = CANVAS_H - 102
    draw.line([(pad_x, footer_y - 24), (CANVAS_W - pad_x, footer_y - 24)], fill=(148, 163, 184), width=1)
    if handle:
        draw.text((pad_x, footer_y), handle, font=font_footer, fill=white)

    right_label = "Save & Share 🔖" if is_last else "Swipe →"
    r_box = draw.textbbox((0, 0), right_label, font=font_footer)
    rw = r_box[2] - r_box[0]
    draw.text((CANVAS_W - pad_x - rw, footer_y), right_label, font=font_footer, fill=accent_rgb)

    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def parse_script_to_slides(script_text: str) -> List[Dict[str, str]]:
    """Mengubah teks script dari Bank Konten menjadi daftar slide terstruktur."""
    slides: List[Dict[str, str]] = []
    blocks = re.split(r"\[Slide\s+\d+[^\]]*\]", script_text or "")
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        head_match = re.search(r"Headline:\s*(.+)", block)
        isi_match = re.search(r"Isi:\s*(.+)", block)
        if head_match or isi_match:
            slides.append({
                "headline": head_match.group(1).strip() if head_match else "",
                "isi_teks": isi_match.group(1).strip() if isi_match else "",
            })
    return slides


def slides_to_zip_bytes(rendered_slides: List[Tuple[str, bytes]]) -> bytes:
    """Mengemas seluruh gambar slide PNG menjadi 1 file ZIP siap download."""
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, img_bytes in rendered_slides:
            zf.writestr(filename, img_bytes)
    return zip_buf.getvalue()
