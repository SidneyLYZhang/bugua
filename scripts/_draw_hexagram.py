# -*- coding: utf-8 -*-
"""绘制中文版卦象结构示意图，替换 Commons 上英文标注的同类图。

以既济卦（䷾）为例，标出六爻次序、下卦上卦、阳爻阴爻。
"""
import os
from PIL import Image, ImageDraw, ImageFont

OUT = r"K:\bugua\assets\pics\02_卦象结构示意.png"
FONT = r"C:\Windows\Fonts\msyh.ttc"

W, H = 1400, 1000
BG = (255, 255, 255)
INK = (26, 26, 26)
GREY = (110, 110, 110)
BLUE = (30, 80, 150)
RED = (160, 40, 40)
GREEN = (40, 110, 70)

f_title = ImageFont.truetype(FONT, 46)
f_label = ImageFont.truetype(FONT, 34)
f_small = ImageFont.truetype(FONT, 28)
f_num = ImageFont.truetype(FONT, 40)


def line(d, y, yang, x0, x1, th):
    """画一爻。阳爻为实线，阴爻为断线。"""
    if yang:
        d.rectangle([x0, y - th // 2, x1, y + th // 2], fill=INK)
    else:
        gap = (x1 - x0) * 0.16
        mid = (x0 + x1) / 2
        d.rectangle([x0, y - th // 2, mid - gap / 2, y + th // 2], fill=INK)
        d.rectangle([mid + gap / 2, y - th // 2, x1, y + th // 2], fill=INK)


def main():
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    d.text((W // 2, 60), "卦象结构示意（以既济卦为例）", font=f_title,
           fill=INK, anchor="mm")

    # 既济：下离上坎，初九、六二、九三、六四、九五、上六
    yao = [(True, "初九"), (False, "六二"), (True, "九三"),
           (False, "六四"), (True, "九五"), (False, "上六")]

    x0, x1 = 480, 900
    th = 34
    top, gap = 190, 96

    for i, (yang, name) in enumerate(yao):
        y = top + (5 - i) * gap
        line(d, y, yang, x0, x1, th)
        d.text((x0 - 70, y), str(i + 1), font=f_num, fill=RED, anchor="mm")
        d.text((x1 + 40, y), name, font=f_label, fill=GREY, anchor="lm")

    # 左侧：自下而上
    ax = 330
    d.line([ax, top + 5 * gap + 40, ax, top - 40], fill=GREY, width=3)
    d.polygon([(ax, top - 62), (ax - 12, top - 36), (ax + 12, top - 36)], fill=GREY)
    d.text((ax - 24, top + 2.5 * gap), "自下\n而上", font=f_small,
           fill=GREY, anchor="rm", spacing=6)

    # 右侧：上卦、下卦
    bx = 1040
    for (label, i0, i1, color) in [("上卦 坎", 3, 5, BLUE), ("下卦 离", 0, 2, GREEN)]:
        y_hi = top + (5 - i1) * gap - 30
        y_lo = top + (5 - i0) * gap + 30
        d.line([bx, y_hi, bx, y_lo], fill=color, width=4)
        d.line([bx - 14, y_hi, bx + 14, y_hi], fill=color, width=4)
        d.line([bx - 14, y_lo, bx + 14, y_lo], fill=color, width=4)
        d.text((bx + 30, (y_hi + y_lo) / 2), label, font=f_label,
               fill=color, anchor="lm")

    # 图例
    ly = 850
    d.rectangle([x0, ly - th // 2, x0 + 120, ly + th // 2], fill=INK)
    d.text((x0 + 140, ly), "阳爻（九）", font=f_small, fill=INK, anchor="lm")
    line(d, ly, False, x0 + 330, x0 + 450, th)
    d.text((x0 + 470, ly), "阴爻（六）", font=f_small, fill=INK, anchor="lm")

    d.text((W // 2, 940), "初爻在下，上爻在上；遇某卦之某卦，以动爻所在之爻辞为占",
           font=f_small, fill=GREY, anchor="mm")

    im.save(OUT)
    print("saved", OUT, im.size)


if __name__ == "__main__":
    main()
