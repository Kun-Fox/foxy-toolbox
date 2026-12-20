# -*- coding: utf-8 -*-
"""把拆好的 PSD 渲染成预览图。

关键：先 alpha_composite 到浅底上，再缩放 RGB —— 直接缩放带 alpha 的图会因为
透明区 RGB 是黑的而在边缘混出一圈暗边，看起来就像"毛边"。
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PSD = r"F:\kunfox\Foxy\live2d\拆层\Foxy-拆层.psd"
OUTDIR = r"F:\kunfox\Foxy\live2d\拆层"
BG = (236, 236, 239)
FONT = r"C:\Windows\Fonts\msyh.ttc"


def layer_full(psd, lyr):
    im = lyr.topil().convert("RGBA")
    if im.size == psd.size:
        return im
    full = Image.new("RGBA", psd.size, (0, 0, 0, 0))
    full.paste(im, (lyr.bbox[0], lyr.bbox[1]))
    return full


def flatten(img, bg=BG):
    canvas = Image.new("RGBA", img.size, bg + (255,))
    canvas.alpha_composite(img)
    return canvas.convert("RGB")


def main():
    from psd_tools import PSDImage
    psd = PSDImage.open(PSD)
    layers = [layer_full(psd, l) for l in psd]     # 文件顺序 = 从下到上
    names = [l.name for l in psd]
    order = list(reversed(names))                   # 显示时从上到下
    imgs = list(reversed(layers))

    TW = 420
    TH = int(TW * psd.size[1] / psd.size[0])
    cols = 2
    rows = (len(order) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * TW, rows * (TH + 30)), BG)
    d = ImageDraw.Draw(sheet)
    try:
        f = ImageFont.truetype(FONT, 20)
    except Exception:
        f = None
    for i, (nm, im) in enumerate(zip(order, imgs)):
        flat = flatten(im).resize((TW, TH), Image.LANCZOS)
        cx, cy = (i % cols) * TW, (i // cols) * (TH + 30)
        sheet.paste(flat, (cx, cy))
        d.text((cx + 10, cy + TH + 4), "%02d  %s" % (len(order) - 1 - i, nm),
               fill=(30, 30, 30), font=f)
    p = os.path.join(OUTDIR, "分层总览.jpg")
    sheet.save(p, quality=90)
    print("saved", p, sheet.size)

    # 1:1 边缘特写（判断切割线是否干净，不做任何缩放）
    probe = None
    for nm, im in zip(order, imgs):
        if nm == "侧发左":
            probe = im
            break
    if probe is not None:
        crop = (300, 620, 460, 940)
        flat = flatten(probe).crop(crop)
        flat = flat.resize((flat.width * 2, flat.height * 2), Image.NEAREST)
        p2 = os.path.join(OUTDIR, "边缘特写-2x.png")
        flat.save(p2)
        print("saved", p2, flat.size)


if __name__ == "__main__":
    main()
