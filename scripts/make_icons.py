#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 PWA 雷达主题图标（浅色图形 + 深蓝底）。"""
import math
import pathlib
from PIL import Image, ImageDraw

APP = pathlib.Path(__file__).resolve().parent.parent / "app"
NAVY = (18, 58, 94, 255)
RING = (210, 230, 248, 210)
SWEEP = (110, 185, 240, 105)
DOT = (255, 214, 120, 255)
WHITE = (255, 255, 255, 255)


def make(size, name, maskable=False):
    img = Image.new("RGBA", (size, size), NAVY)
    d = ImageDraw.Draw(img, "RGBA")
    scale = 0.68 if maskable else 0.86
    cx = cy = size / 2
    r = size * scale / 2
    for f in (0.32, 0.58, 0.84):
        rr = r * f
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=RING, width=max(2, size // 90))
    d.line([cx - r, cy, cx + r, cy], fill=RING, width=max(2, size // 110))
    d.line([cx, cy - r, cx, cy + r], fill=RING, width=max(2, size // 110))
    # 雷达扫描扇形
    d.pieslice([cx - r * 0.84, cy - r * 0.84, cx + r * 0.84, cy + r * 0.84],
               start=-52, end=-8, fill=SWEEP)
    d.line([cx, cy, cx + r * 0.84 * math.cos(math.radians(-30)),
            cy + r * 0.84 * math.sin(math.radians(-30))],
           fill=WHITE, width=max(3, size // 70))
    # 命中点
    for ang, dist, rad in ((-30, 0.56, 0.055), (135, 0.42, 0.04)):
        px = cx + r * dist * math.cos(math.radians(ang))
        py = cy + r * dist * math.sin(math.radians(ang))
        rr = size * rad
        d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=DOT)
    cr = size * 0.045
    d.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=WHITE)
    img.convert("RGB").save(APP / name, "PNG", optimize=True)
    print("icon", name, size)


if __name__ == "__main__":
    make(192, "icon-192.png")
    make(512, "icon-512.png")
    make(512, "icon-maskable-512.png", maskable=True)
    make(180, "apple-touch-icon.png", maskable=True)
