#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Core image text overlay & watermark-crop engine (Pillow)."""
import base64
import io
import os
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont


def find_font(explicit: Optional[str] = None) -> str:
    candidates = []
    if explicit:
        candidates.append(explicit)
    candidates.extend([
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ])
    for path in candidates:
        if os.path.exists(path):
            try:
                ImageFont.truetype(path, 24)
                return path
            except OSError:
                continue
    raise RuntimeError("未找到可用的中文字体，请通过 font 参数或系统安装 Noto Sans CJK / 黑体字体")


def find_missing_glyphs(font: ImageFont.FreeTypeFont, text: str) -> List[str]:
    undef_mask = list(font.getmask("\uffff"))
    missing: List[str] = []
    for ch in text:
        if ch.isspace():
            continue
        mask = list(font.getmask(ch))
        if mask == undef_mask or len(mask) == 0:
            if ch not in missing:
                missing.append(ch)
    return missing


def hex_to_rgb(value: str, default: Tuple[int, int, int]) -> Tuple[int, int, int]:
    if not value:
        return default
    value = value.lstrip("#")
    try:
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))
    except (ValueError, IndexError):
        return default


def extend_left(image: Image.Image, target_width: int) -> Image.Image:
    w, h = image.size
    if target_width <= w:
        return image
    edge = image.crop((0, 0, min(80, w), h)).resize((target_width - w, h), Image.BICUBIC)
    out = Image.new("RGB", (target_width, h))
    out.paste(edge, (0, 0))
    out.paste(image, (target_width - w, 0))
    return out


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    if max_width <= 0:
        return text.splitlines() or [text]
    wrapped: List[str] = []
    for paragraph in text.splitlines() or [""]:
        if not paragraph:
            wrapped.append("")
            continue
        current = ""
        for ch in paragraph:
            candidate = current + ch
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if current and (bbox[2] - bbox[0]) > max_width:
                wrapped.append(current)
                current = ch.lstrip() if ch == " " else ch
            else:
                current = candidate
        if current:
            wrapped.append(current)
    return wrapped


def render_overlay_image(
    image_base64: Optional[str],
    texts: List[str],
    ratio: str = "5:2",
    height: int = 768,
    sizes: Optional[List[int]] = None,
    colors: Optional[List[str]] = None,
    positions: Optional[List[Tuple[int, int]]] = None,
    crop_top: int = 0,
    crop_bottom: int = 0,
    extend_left_enabled: bool = False,
    shadow: int = 4,
    scrim: int = 0,
    max_width: int = 0,
    line_gap: int = 14,
    strict_glyphs: bool = False,
    font_path: Optional[str] = None,
) -> dict:
    if not texts:
        raise ValueError("texts 不能为空，至少需要一行文字")

    rw, rh = (float(x) for x in ratio.split(":"))
    if rw <= 0 or rh <= 0:
        raise ValueError("ratio 必须为正数比例，例如 5:2 或 16:9")
    target_w = round(height * rw / rh)

    if image_base64:
        raw = image_base64.split(",", 1)[-1]
        img = Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGB")
    else:
        # 若未提供底图，生成极简深蓝科技渐变底图用于演示或快速出图
        img = Image.new("RGB", (target_w, height), (18, 28, 46))
        bg_draw = ImageDraw.Draw(img)
        for x in range(target_w):
            r = int(15 + 22 * x / max(1, target_w))
            g = int(23 + 28 * x / max(1, target_w))
            b = int(42 + 44 * x / max(1, target_w))
            bg_draw.line([(x, 0), (x, height)], fill=(r, g, b))

    if crop_top or crop_bottom:
        box = (0, crop_top, img.width, img.height - crop_bottom)
        if box[2] <= box[0] or box[3] <= box[1]:
            raise ValueError("裁切区域无效")
        img = img.crop(box)

    if extend_left_enabled:
        scaled_w = max(1, round(img.width * height / img.height))
        img = img.resize((scaled_w, height), Image.BICUBIC)
        if scaled_w < target_w:
            img = extend_left(img, target_w)
        elif scaled_w > target_w:
            img = img.crop((scaled_w - target_w, 0, scaled_w, height))
    else:
        img = img.resize((target_w, height), Image.BICUBIC)

    img = img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    count = len(texts)
    resolved_sizes = list(sizes or [64])
    while len(resolved_sizes) < count:
        resolved_sizes.append(resolved_sizes[-1])
    resolved_colors = [hex_to_rgb(c, (255, 255, 255)) for c in (colors or ["#ffffff"])]
    while len(resolved_colors) < count:
        resolved_colors.append(resolved_colors[-1])
    resolved_positions = list(positions or [(60, 120 + i * 120) for i in range(count)])
    while len(resolved_positions) < count:
        lx, ly = resolved_positions[-1]
        resolved_positions.append((lx, ly + 120))

    actual_font = find_font(font_path)
    warnings: List[str] = []
    render_items = []
    prev_bottom = 0

    for text, size, color, pos in zip(texts, resolved_sizes, resolved_colors, resolved_positions):
        font = ImageFont.truetype(actual_font, size)
        missing = find_missing_glyphs(font, text)
        if missing:
            msg = f"字体 {os.path.basename(actual_font)} 缺少字符字形: {''.join(missing)}"
            if strict_glyphs:
                raise ValueError(msg)
            warnings.append(msg)

        x = max(16, min(int(pos[0]), target_w - 80))
        y = max(int(pos[1]), prev_bottom + line_gap if prev_bottom > 0 else int(pos[1]))
        eff_max_w = max_width if max_width > 0 else max(80, target_w - x - 40)

        for sub in wrap_text(draw, text, font, eff_max_w):
            bbox = draw.textbbox((x, y), sub, font=font)
            line_h = max(size, bbox[3] - bbox[1])
            render_items.append((sub, font, color, (x, y), bbox))
            prev_bottom = y + line_h
            y = prev_bottom + line_gap

    if scrim > 0 and render_items:
        pad = 24
        x1 = max(0, min(item[4][0] for item in render_items) - pad)
        y1 = max(0, min(item[4][1] for item in render_items) - pad)
        x2 = min(target_w, max(item[4][2] for item in render_items) + pad)
        y2 = min(height, max(item[4][3] for item in render_items) + pad)
        draw.rounded_rectangle((x1, y1, x2, y2), radius=16, fill=(0, 0, 0, max(0, min(255, scrim))))

    for sub, font, color, pos, _ in render_items:
        if shadow:
            draw.text((pos[0] + 3, pos[1] + shadow), sub, font=font, fill=(0, 0, 0, 200))
        draw.text(pos, sub, font=font, fill=color + (255,))

    out = Image.alpha_composite(img, overlay).convert("RGB")
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    out_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    return {
        "width": out.width,
        "height": out.height,
        "format": "png",
        "font": os.path.basename(actual_font),
        "warnings": warnings,
        "image_base64": out_b64,
    }
