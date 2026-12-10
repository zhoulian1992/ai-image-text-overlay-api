#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""去除图片角标/水印：裁掉边缘，或用邻近背景覆盖。

用法：
  python3 remove_watermark.py --input base.png --output clean.png \
      --mode crop --crop-bottom 124
  python3 remove_watermark.py --input base.png --output clean.png \
      --mode patch --region 1300,940,1500,1024
"""
import argparse
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("需要 Pillow：用 bash detect_python.sh 找解释器，或 pip install pillow")


def main():
    ap = argparse.ArgumentParser(description="去除图片边缘水印/角标")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--mode", choices=["crop", "patch"], default="crop")
    ap.add_argument("--crop-top", type=int, default=0)
    ap.add_argument("--crop-bottom", type=int, default=0)
    ap.add_argument("--crop-left", type=int, default=0)
    ap.add_argument("--crop-right", type=int, default=0)
    ap.add_argument("--region", help="patch 模式：x1,y1,x2,y2")
    args = ap.parse_args()

    img = Image.open(args.input).convert("RGB")

    if args.mode == "crop":
        box = (args.crop_left, args.crop_top,
               img.width - args.crop_right, img.height - args.crop_bottom)
        if box[2] <= box[0] or box[3] <= box[1]:
            sys.exit("裁切区域无效")
        img = img.crop(box)
    else:
        if not args.region:
            sys.exit("patch 模式必须提供 --region x1,y1,x2,y2")
        x1, y1, x2, y2 = (int(v) for v in args.region.split(","))
        draw = ImageDraw.Draw(img)
        # 用目标区域正上方的同宽色带向下铺，适合纯色/渐变背景
        band_h = min(y2 - y1, max(1, y1 // 4))
        strip = img.crop((x1, max(0, y1 - band_h), x2, y1))
        for y in range(y1, y2, band_h):
            img.paste(strip, (x1, y))

    img.save(args.output, quality=95)
    print(f"OK  {args.output}  {img.width}x{img.height}")


if __name__ == "__main__":
    main()
