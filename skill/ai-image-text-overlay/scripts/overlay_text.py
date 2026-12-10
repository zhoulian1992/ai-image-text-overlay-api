#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在底图上叠加精确文字，避免 AI 生图文字乱码。

依赖：Pillow（pip install pillow）。
注意：本机可能有多个 Python，Pillow 未必装在默认的 python3 上。运行前用
  bash scripts/detect_python.sh
找出带 Pillow 的解释器；若一个都没有，改用 MATLAB 脚本 overlay_text.m。

示例：
  python3 overlay_text.py --input base.png --output cover.png \
      --text "AI生图一写中文就乱码？" --text "那别让它写字" \
      --ratio 5:2 --sizes 66,88 --colors "#1a1714,#eb5c14" \
      --positions "48,205;48,350" --extend-left --crop-bottom 124
"""
import argparse
import os
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit("需要 Pillow：pip install pillow（或改用 scripts/overlay_text.m）")


def find_font(explicit=None):
    """跨平台查找可用中文字体；显式路径优先，并验证可被 FreeType 打开。"""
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
    raise RuntimeError("未找到可用的中文字体，请用 --font 指定 .ttf/.ttc 路径")


def find_missing_glyphs(font, text):
    """检测字体中缺失字形的字符（避免渲染出方框 □）。"""
    undef_mask = list(font.getmask("\uffff"))
    missing = []
    for ch in text:
        if ch.isspace():
            continue
        mask = list(font.getmask(ch))
        if mask == undef_mask or len(mask) == 0:
            if ch not in missing:
                missing.append(ch)
    return missing


def hex_to_rgb(value, default):
    if not value:
        return default
    value = value.lstrip("#")
    try:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return default


def extend_left(image, target_width):
    """用左边缘 80 列横向延展，补足留白（保持主体等比不压扁）。"""
    w, h = image.size
    if target_width <= w:
        return image
    edge = image.crop((0, 0, min(80, w), h)).resize((target_width - w, h), Image.BICUBIC)
    out = Image.new("RGB", (target_width, h))
    out.paste(edge, (0, 0))
    out.paste(image, (target_width - w, 0))
    return out


def parse_positions(raw, count):
    if not raw:
        return [(60, 100 + i * 120) for i in range(count)]
    parts = [p.strip() for p in raw.split(";") if p.strip()]
    result = []
    for part in parts[:count]:
        x, _, y = part.partition(",")
        result.append((int(x.strip()), int(y.strip())))
    while len(result) < count:
        last_x, last_y = result[-1] if result else (60, 100)
        result.append((last_x, last_y + 120))
    return result


def parse_csv(raw, count, default):
    if not raw:
        return [default] * count
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    result = parts[:count]
    while len(result) < count:
        result.append(result[-1] if result else default)
    return result


def wrap_text(draw, text, font, max_width):
    """按最大像素宽度自动换行（支持中英文混排与显式 \\n）。"""
    if max_width <= 0:
        return text.splitlines() or [text]
    wrapped = []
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


def main():
    parser = argparse.ArgumentParser(description="无字底图 + 精确叠字，输出无水印封面")
    parser.add_argument("--input", required=True, help="无字底图路径")
    parser.add_argument("--output", required=True, help="成品输出路径")
    parser.add_argument("--text", action="append", default=[], help="文字行，可重复；也可写 'A|B' 单行")
    parser.add_argument("--ratio", default="5:2", help="输出宽高比，如 5:2 / 2.35:1 / 1:1")
    parser.add_argument("--height", type=int, default=768, help="输出高度像素")
    parser.add_argument("--font", help="中文字体 .ttf/.ttc 路径")
    parser.add_argument("--sizes", help="各行字号，逗号分隔，如 66,88")
    parser.add_argument("--colors", help="各行颜色，逗号分隔，如 '#1a1714,#eb5c14'")
    parser.add_argument("--positions", help="各行左上角坐标，分号分隔，如 '48,205;48,350'")
    parser.add_argument("--crop-top", type=int, default=0, help="从顶部裁掉的像素（去角标）")
    parser.add_argument("--crop-bottom", type=int, default=0, help="从底部裁掉的像素（去角标）")
    parser.add_argument("--extend-left", action="store_true", help="主体等比缩放到目标高度后，左侧用边缘延展补足宽度")
    parser.add_argument("--shadow", type=int, default=4, help="阴影偏移像素，0 关闭")
    parser.add_argument("--scrim", type=int, default=0, help="文字区域半透明暗板透明度 0-255（0 关闭）")
    parser.add_argument("--max-width", type=int, default=0, help="单行最大像素宽度，0 表示自动按右安全边距换行")
    parser.add_argument("--line-gap", type=int, default=14, help="换行及段落最小行间距像素")
    parser.add_argument("--strict-glyphs", action="store_true", help="遇到字体缺失的字符时报错退出")
    args = parser.parse_args()

    lines = []
    for item in args.text:
        lines.extend(item.split("|"))
    if not lines:
        sys.exit("至少提供一行 --text")

    rw, rh = (float(x) for x in args.ratio.split(":"))
    target_w = round(args.height * rw / rh)

    img = Image.open(args.input).convert("RGB")
    if args.crop_top or args.crop_bottom:
        box = (0, args.crop_top, img.width, img.height - args.crop_bottom)
        if box[2] <= box[0] or box[3] <= box[1]:
            sys.exit("裁切区域无效")
        img = img.crop(box)

    if args.extend_left:
        # 先将主体等比缩放到目标高度，再向左延展或右对齐裁切，防止画面被压扁
        scaled_w = max(1, round(img.width * args.height / img.height))
        img = img.resize((scaled_w, args.height), Image.BICUBIC)
        if scaled_w < target_w:
            img = extend_left(img, target_w)
        elif scaled_w > target_w:
            img = img.crop((scaled_w - target_w, 0, scaled_w, args.height))
    else:
        img = img.resize((target_w, args.height), Image.BICUBIC)

    img = img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    sizes = [int(x) for x in parse_csv(args.sizes, len(lines), "72")]
    colors = [hex_to_rgb(c, (26, 23, 20)) for c in parse_csv(args.colors, len(lines), "")]
    positions = parse_positions(args.positions, len(lines))
    font_path = find_font(args.font)

    # 先计算所有换行后文本与真实边界框，防止溢出或重叠
    render_items = []
    prev_bottom = 0
    for text, size, color, pos in zip(lines, sizes, colors, positions):
        font = ImageFont.truetype(font_path, size)
        missing = find_missing_glyphs(font, text)
        if missing:
            msg = f"字体 {os.path.basename(font_path)} 缺少字符字形: {''.join(missing)}"
            if args.strict_glyphs:
                sys.exit(msg)
            print(f"[WARN] {msg}", file=sys.stderr)

        x = max(16, min(pos[0], target_w - 80))
        y = max(pos[1], prev_bottom + args.line_gap if prev_bottom > 0 else pos[1])
        max_w = args.max_width if args.max_width > 0 else max(80, target_w - x - 40)

        sub_lines = wrap_text(draw, text, font, max_w)
        for sub in sub_lines:
            bbox = draw.textbbox((x, y), sub, font=font)
            line_h = max(size, bbox[3] - bbox[1])
            render_items.append((sub, font, color, (x, y), bbox))
            prev_bottom = y + line_h
            y = prev_bottom + args.line_gap

    # 可选绘制半透明暗板（提升复杂背景文字可读性）
    if args.scrim > 0 and render_items:
        pad = 24
        x1 = max(0, min(item[4][0] for item in render_items) - pad)
        y1 = max(0, min(item[4][1] for item in render_items) - pad)
        x2 = min(target_w, max(item[4][2] for item in render_items) + pad)
        y2 = min(args.height, max(item[4][3] for item in render_items) + pad)
        alpha = max(0, min(255, args.scrim))
        draw.rounded_rectangle((x1, y1, x2, y2), radius=16, fill=(0, 0, 0, alpha))

    # 先画阴影，再画正文
    for sub, font, color, pos, _ in render_items:
        if args.shadow:
            draw.text((pos[0] + 3, pos[1] + args.shadow), sub, font=font, fill=(0, 0, 0, 200))
        draw.text(pos, sub, font=font, fill=color + (255,))

    out = Image.alpha_composite(img, overlay).convert("RGB")
    out.save(args.output, quality=95)
    print(f"OK  {args.output}  {out.width}x{out.height}")


if __name__ == "__main__":
    main()
