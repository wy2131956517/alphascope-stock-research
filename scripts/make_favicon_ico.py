"""生成 Windows 快捷方式用的 AlphaScope 图标（docs/favicon.ico）。

图形与 docs/favicon.svg 保持一致：蓝紫渐变圆角方块 + 白色字母 A。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "favicon.ico"

SIZE = 256
SS = 4  # 超采样倍数，边缘更平滑
C0 = (0x25, 0x63, 0xEB)
C1 = (0x7C, 0x3A, 0xED)


def gradient(size: int) -> Image.Image:
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * (size - 1))
            px[x, y] = (
                round(C0[0] + (C1[0] - C0[0]) * t),
                round(C0[1] + (C1[1] - C0[1]) * t),
                round(C0[2] + (C1[2] - C0[2]) * t),
            )
    return img


def build() -> Image.Image:
    s = SIZE * SS
    k = s / 64
    grad = gradient(s)

    mask = Image.new("L", (s, s), 0)
    d = ImageDraw.Draw(mask)
    radius = round(14 * k)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=radius, fill=255)

    # 白色字母 A（外轮廓减去内部三角），坐标取自 favicon.svg 的 64x64 viewBox
    outer = [(14, 50), (28, 14), (36, 14), (50, 50), (41.8, 50), (39, 42), (24.8, 42), (22, 50)]
    inner = [(32, 20.8), (26.4, 34.8), (37.6, 34.8)]
    letter = Image.new("L", (s, s), 0)
    ld = ImageDraw.Draw(letter)
    ld.polygon([(x * k, y * k) for x, y in outer], fill=255)
    ld.polygon([(x * k, y * k) for x, y in inner], fill=0)

    white = Image.new("RGB", (s, s), (255, 255, 255))
    img = Image.composite(white, grad, letter)
    img.putalpha(mask)
    return img.resize((SIZE, SIZE), Image.LANCZOS)


def main() -> None:
    img = build()
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(OUT, format="ICO", sizes=sizes)
    print(f"已生成 {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()