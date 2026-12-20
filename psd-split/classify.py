# -*- coding: utf-8 -*-
"""把立绘按颜色/几何粗分类，输出可视化，用于人工核对分层区域是否合理。"""
import numpy as np
from PIL import Image
import os, sys

SRC = r"F:\kunfox\Foxy\live2d\261129透明-净化.png"
OUTDIR = r"F:\kunfox\Foxy\live2d\拆层"


def hsv_arrays(rgb):
    r, g, b = rgb[..., 0] / 255.0, rgb[..., 1] / 255.0, rgb[..., 2] / 255.0
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    d = mx - mn
    v = mx
    s = np.where(mx > 0, d / np.maximum(mx, 1e-9), 0.0)
    h = np.zeros_like(mx)
    m = d > 1e-9
    idx = m & (mx == r); h[idx] = ((g - b)[idx] / d[idx]) % 6
    idx = m & (mx == g); h[idx] = ((b - r)[idx] / d[idx]) + 2
    idx = m & (mx == b); h[idx] = ((r - g)[idx] / d[idx]) + 4
    return h * 60.0, s, v


def main():
    im = Image.open(SRC).convert("RGBA")
    a = np.asarray(im).astype(np.float64)
    rgb, alpha = a[..., :3], a[..., 3]
    h, s, v = hsv_arrays(rgb)
    solid = alpha > 8

    skin = (h >= 5) & (h <= 40) & (s >= 0.10) & (s <= 0.45) & (v > 0.72) & solid
    hair = (((h >= 300) | (h <= 20)) & (s >= 0.10) & (s <= 0.55) &
            (v >= 0.18) & (v <= 0.72) & solid)
    navy = (h >= 180) & (h <= 240) & (s >= 0.08) & (v < 0.55) & solid
    white = (s < 0.10) & (v > 0.80) & solid
    dark = (v < 0.30) & solid

    def stat(name, m):
        ys, xs = np.where(m)
        if len(ys) == 0:
            print("%-8s 0" % name); return
        print("%-8s n=%7d  x %4d..%4d  y %4d..%4d" % (name, m.sum(), xs.min(), xs.max(), ys.min(), ys.max()))

    print("画布:", im.size)
    for n, m in (("skin", skin), ("hair", hair), ("navy", navy), ("white", white), ("dark", dark)):
        stat(n, m)

    # 可视化
    vis = np.zeros((*solid.shape, 3), dtype=np.uint8)
    vis[hair] = (200, 60, 120)
    vis[skin] = (245, 210, 180)
    vis[navy] = (40, 60, 120)
    vis[white] = (250, 250, 250)
    vis[dark] = (20, 20, 20)
    vis[~(solid)] = (0, 0, 0)
    os.makedirs(OUTDIR, exist_ok=True)
    Image.fromarray(vis).save(os.path.join(OUTDIR, "分类预览.png"))
    print("已存 分类预览.png")


if __name__ == "__main__":
    main()
