# -*- coding: utf-8 -*-
"""检查一个 PSD：列出图层、导出分层总览、可选与原图逐像素比对。

用法:
  python inspect_psd.py <psd> [outdir] [--ref <png>]
"""
import sys, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from psd_tools import PSDImage


def label_font(size=18):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ref = None
    for i, a in enumerate(sys.argv):
        if a == "--ref" and i + 1 < len(sys.argv):
            ref = sys.argv[i + 1]
    psd_path = args[0]
    outdir = args[1] if len(args) > 1 else os.path.dirname(psd_path)
    os.makedirs(outdir, exist_ok=True)

    psd = PSDImage.open(psd_path)
    W, H = psd.size
    print("画布:", W, H)
    layers = list(psd)
    print("图层数:", len(layers))
    print()
    print("%-3s %-22s %-6s %-22s %s" % ("#", "名称", "可见", "bbox(l,t,r,b)", "不透明像素"))
    for i, l in enumerate(layers):
        im = l.topil()
        a = np.asarray(im.convert("RGBA"))[..., 3]
        print("%-3d %-22s %-6s %-22s %d" % (i, l.name, l.visible, str(l.bbox), int((a > 8).sum())))

    # 合成校验
    comp = psd.composite(force=True)
    comp_arr = np.asarray(comp.convert("RGBA")).astype(int)
    print()
    if ref:
        src = np.asarray(Image.open(ref).convert("RGBA")).astype(int)
        if src.shape == comp_arr.shape:
            d = np.abs(src - comp_arr).max(axis=2)
            solid = (src[..., 3] > 8) & (comp_arr[..., 3] > 8)
            print("合成 vs 原图: max=%d mean=%.4f  solid上diff>4=%d" % (
                d.max(), d.mean(), int(((d > 4) & solid).sum())))
        else:
            print("尺寸不一致，跳过比对: ref", src.shape, "comp", comp_arr.shape)

    # 分层总览（浅底，先合成到底色再缩放，避免透明区黑边渗入）
    cols = 6
    TW, TH = 190, 285
    rows = (len(layers) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * TW, rows * TH), (238, 238, 240))
    d = ImageDraw.Draw(sheet)
    font = label_font(16)
    for i, l in enumerate(layers):
        im = l.topil().convert("RGBA")
        full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        full.paste(im, (l.bbox[0], l.bbox[1]))
        bg = Image.new("RGBA", (W, H), (238, 238, 241, 255))
        bg.alpha_composite(full)
        thumb = bg.convert("RGB").resize((TW - 10, int((TW - 10) * H / W)), Image.LANCZOS)
        cx, cy = (i % cols) * TW, (i // cols) * TH
        sheet.paste(thumb, (cx + 5, cy + 5))
        d.text((cx + 6, cy + TH - 24), "%02d %s" % (i, l.name[:16]), fill=(20, 20, 20), font=font)
    out = os.path.join(outdir, "总览.png")
    sheet.save(out)
    print()
    print("已存:", out)


if __name__ == "__main__":
    main()
