import io
import os
import re
import zipfile
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps


CANVAS_W = 1080
CANVAS_H = 1350

FONT_EXTRABOLD_PATH = os.path.join("assets", "fonts", "PlusJakartaSans-ExtraBold.ttf")
FONT_BOLD_PATH = os.path.join("assets", "fonts", "PlusJakartaSans-Bold.ttf")
FONT_REG_PATH = os.path.join("assets", "fonts", "PlusJakartaSans-Regular.ttf")


def _load_font(path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in [path, FONT_BOLD_PATH, FONT_REG_PATH]:
        if os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, size=size)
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


def _hex_to_rgb(hex_color: str, default: Tuple[int, int, int] = (239, 229, 206)) -> Tuple[int, int, int]:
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


def _create_editorial_bg() -> Image.Image:
    """Latar abu-abu/taupe editorial lembut jika user belum meng-upload foto."""
    base = Image.new("RGB", (CANVAS_W, CANVAS_H), (128, 125, 118))
    draw = ImageDraw.Draw(base)
    top_rgb = (145, 141, 134)
    bot_rgb = (98, 95, 89)
    for y in range(CANVAS_H):
        ratio = y / CANVAS_H
        r = int(top_rgb[0] * (1 - ratio) + bot_rgb[0] * ratio)
        g = int(top_rgb[1] * (1 - ratio) + bot_rgb[1] * ratio)
        b = int(top_rgb[2] * (1 - ratio) + bot_rgb[2] * ratio)
        draw.line([(0, y), (CANVAS_W, y)], fill=(r, g, b))
    return base


def _grade_editorial_photo(image: Image.Image, brightness_dim: float = 0.85) -> Image.Image:
    """Memberikan tone netral/desaturasi halus ala editorial finansial."""
    img = ImageOps.fit(image.convert("RGB"), (CANVAS_W, CANVAS_H), method=Image.Resampling.LANCZOS)
    img = ImageEnhance.Color(img).enhance(0.72)
    img = ImageEnhance.Brightness(img).enhance(brightness_dim)
    return img


def _draw_text_with_soft_shadow(
    base_rgba: Image.Image,
    pos: Tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill_rgb: Tuple[int, int, int],
    shadow_alpha: int = 110,
) -> Image.Image:
    shadow_layer = Image.new("RGBA", base_rgba.size, (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow_layer)
    s_draw.text((pos[0], pos[1] + 4), text, font=font, fill=(10, 10, 12, shadow_alpha))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=8))

    out = Image.alpha_composite(base_rgba, shadow_layer)
    t_draw = ImageDraw.Draw(out)
    t_draw.text(pos, text, font=font, fill=(*fill_rgb, 255))
    return out


def render_editorial_slide(
    headline: str,
    body: str,
    slide_num: int,
    total_slides: int,
    bg_image: Optional[Image.Image] = None,
    handle: str = "",
    cream_hex: str = "#EFE5CE",
    position: str = "top",
    scrim_darkness: float = 0.72,
    cta_badge: str = "Save & Share",
) -> bytes:
    """Merender slide bergaya Editorial Minimalist (seperti @hermoneyfinancial):
    - Slide 1 (Cover): Centered stack + warm cream highlight bar.
    - Slide Tengah: Left-aligned di area kosong atas/bawah, tanpa box/border.
    - Slide Terakhir (Outro): Centered headline + subhead + warm cream CTA bar.
    """
    dim = max(0.62, min(0.92, 1.25 - (scrim_darkness * 0.5)))
    if bg_image is not None:
        canvas = _grade_editorial_photo(bg_image, brightness_dim=dim)
    else:
        canvas = _create_editorial_bg()

    canvas_rgba = canvas.convert("RGBA")
    cream_rgb = _hex_to_rgb(cream_hex, default=(239, 229, 206))
    white_rgb = (255, 255, 255)
    charcoal_rgb = (31, 41, 55)

    is_cover = slide_num == 1
    is_outro = total_slides >= 3 and slide_num == total_slides

    temp_draw = ImageDraw.Draw(canvas_rgba)
    pad_x = 84
    max_w = CANVAS_W - (pad_x * 2)

    if is_cover or is_outro:
        # --- CENTERED COVER / OUTRO LAYOUT ---
        font_head = _load_font(FONT_EXTRABOLD_PATH, 78 if is_cover else 72)
        font_sub = _load_font(FONT_REG_PATH, 38)
        font_pill = _load_font(FONT_BOLD_PATH, 34)

        head_lines = _wrap_text(temp_draw, headline.strip(), font_head, max_w)
        sub_lines = _wrap_text(temp_draw, body.strip(), font_sub, max_w - 40)

        head_lh = int((78 if is_cover else 72) * 1.12)
        sub_lh = int(38 * 1.38)

        pill_text = (cta_badge or "Save & Share").strip() if is_outro else ""
        total_h = (len(head_lines) * head_lh) + 26 + (len(sub_lines) * sub_lh)
        if pill_text:
            total_h += 76

        cur_y = max(140, (CANVAS_H - total_h) // 2 - 30)

        for line in head_lines:
            bbox = temp_draw.textbbox((0, 0), line, font=font_head)
            lw = bbox[2] - bbox[0]
            x = (CANVAS_W - lw) // 2
            canvas_rgba = _draw_text_with_soft_shadow(canvas_rgba, (x, cur_y), line, font_head, cream_rgb)
            cur_y += head_lh

        cur_y += 18
        for line in sub_lines:
            if line:
                bbox = temp_draw.textbbox((0, 0), line, font=font_sub)
                lw = bbox[2] - bbox[0]
                x = (CANVAS_W - lw) // 2
                canvas_rgba = _draw_text_with_soft_shadow(canvas_rgba, (x, cur_y), line, font_sub, white_rgb)
            cur_y += sub_lh

        if pill_text:
            cur_y += 22
            p_draw = ImageDraw.Draw(canvas_rgba)
            p_box = p_draw.textbbox((0, 0), pill_text, font=font_pill)
            pw = (p_box[2] - p_box[0]) + 56
            ph = (p_box[3] - p_box[1]) + 28
            px = (CANVAS_W - pw) // 2
            p_draw.rounded_rectangle([px, cur_y, px + pw, cur_y + ph], radius=10, fill=(*cream_rgb, 255))
            p_draw.text((px + 28, cur_y + 12), pill_text, font=font_pill, fill=(*charcoal_rgb, 255))

    else:
        # --- INTERIOR TIP SLIDE (Left-aligned, clean editorial, no box) ---
        font_head = _load_font(FONT_EXTRABOLD_PATH, 62)
        font_body = _load_font(FONT_REG_PATH, 38)

        head_lines = _wrap_text(temp_draw, headline.strip(), font_head, max_w)
        body_lines = _wrap_text(temp_draw, body.strip(), font_body, max_w)

        head_lh = int(62 * 1.15)
        body_lh = int(38 * 1.42)
        total_h = (len(head_lines) * head_lh) + 26 + (len(body_lines) * body_lh)

        pos = position if position in ("top", "center", "bottom") else "top"
        if pos == "bottom":
            cur_y = max(120, CANVAS_H - 130 - total_h)
        elif pos == "center":
            cur_y = max(120, (CANVAS_H - total_h) // 2)
        else:  # top-left default seperti contoh Slide 3
            cur_y = 104

        for line in head_lines:
            canvas_rgba = _draw_text_with_soft_shadow(canvas_rgba, (pad_x, cur_y), line, font_head, cream_rgb)
            cur_y += head_lh

        cur_y += 22
        for line in body_lines:
            if line:
                canvas_rgba = _draw_text_with_soft_shadow(canvas_rgba, (pad_x, cur_y), line, font_body, white_rgb)
            cur_y += body_lh

    # Optional subtle watermark hanya jika user mengisi handle
    if handle.strip():
        font_h = _load_font(FONT_REG_PATH, 24)
        w_draw = ImageDraw.Draw(canvas_rgba)
        w_draw.text((pad_x, CANVAS_H - 64), handle.strip(), font=font_h, fill=(255, 255, 255, 185))

    buf = io.BytesIO()
    canvas_rgba.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_carousel_slide(
    headline: str,
    body: str,
    slide_num: int,
    total_slides: int,
    bg_image: Optional[Image.Image] = None,
    handle: str = "",
    accent_hex: str = "#EFE5CE",
    position: str = "top",
    scrim_darkness: float = 0.72,
    cta_badge: str = "Save & Share",
) -> bytes:
    """Entry point utama renderer Carousel (Editorial Minimalist style)."""
    return render_editorial_slide(
        headline=headline,
        body=body,
        slide_num=slide_num,
        total_slides=total_slides,
        bg_image=bg_image,
        handle=handle,
        cream_hex=accent_hex,
        position=position,
        scrim_darkness=scrim_darkness,
        cta_badge=cta_badge,
    )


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
