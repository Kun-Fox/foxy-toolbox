# -*- coding: utf-8 -*-
"""探测分层所需的几何锚点：脸部包围盒、眼睛、嘴、下巴、耳朵、呆毛。
输出：打印数值 + 一张画了框的调试图。"""
import numpy as np
from PIL import Image, ImageDraw
import os
from classify import hsv_arrays, SRC, OUTDIR


def runs_label(mask):
    """连通块标记（行游程 + 并查集），返回 [(size, (x0,x1,y0,y1)), ...] 与标签图。"""
    h, w = mask.shape
    parent = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(p, q):
        rp, rq = find(p), find(q)
        if rp != rq:
            parent[rq] = rp

    rows, nxt = [], 0
    for y in range(h):
        idx = np.flatnonzero(np.diff(np.concatenate(([0], mask[y].view(np.int8), [0]))))
        cur = []
        for x0, x1 in zip(idx[0::2], idx[1::2]):
            parent[nxt] = nxt
            cur.append((x0, x1, nxt))
            nxt += 1
        rows.append(cur)
        if y > 0:
            prev, i, j = rows[y - 1], 0, 0
            while i < len(prev) and j < len(cur):
                a0, a1, ai = prev[i]
                b0, b1, bi = cur[j]
                if a1 > b0 and b1 > a0:
                    union(ai, bi)
                if a1 < b1:
                    i += 1
                else:
                    j += 1
    comps = {}
    for y in range(h):
        for x0, x1, r in rows[y]:
            comps.setdefault(find(r), []).append((y, x0, x1))
    out = []
    for root, segs in comps.items():
        size = sum(x1 - x0 for (_, x0, x1) in segs)
        x0 = min(s[1] for s in segs); x1 = max(s[2] for s in segs)
        y0 = min(s[0] for s in segs); y1 = max(s[0] for s in segs)
        out.append((size, (x0, x1, y0, y1), root))
    out.sort(key=lambda t: -t[0])
    return out, comps


def main():
    im = Image.open(SRC).convert("RGBA")
    a = np.asarray(im).astype(np.float64)
    rgb, alpha = a[..., :3], a[..., 3]
    h, s, v = hsv_arrays(rgb)
    solid = alpha > 8

    skin = (h >= 5) & (h <= 40) & (s >= 0.10) & (s <= 0.45) & (v > 0.72) & solid
    hair = (((h >= 300) | (h <= 20)) & (s >= 0.10) & (s <= 0.55) &
            (v >= 0.18) & (v <= 0.72) & solid)
    dark = (v < 0.30) & solid

    # ---- 脸：上半部分最大的连通的肤色块 ----
    skin_top = skin.copy()
    skin_top[760:, :] = False
    comps, _ = runs_label(skin_top)
    face = comps[0]
    fx0, fx1, fy0, fy1 = face[1]
    print("脸部包围盒: x %d..%d  y %d..%d  (%dx%d) 面积 %d" % (
        fx0, fx1, fy0, fy1, fx1 - fx0 + 1, fy1 - fy0 + 1, face[0]))

    fcx = (fx0 + fx1) // 2
    fw = fx1 - fx0

    # ---- 眼睛：脸内的深色块 ----
    eye_zone = dark.copy()
    eye_zone[:fy0, :] = False
    eye_zone[fy1, :] = False
    eye_zone[:, :fx0] = False
    eye_zone[:, fx1 + 1:] = False
    ecomps, _ = runs_label(eye_zone)
    candidates = [c for c in ecomps if c[0] > 1500 and (c[1][1] - c[1][0]) > 40]
    print("\n眼睛候选（按面积）:")
    for size, bbox, _ in candidates[:6]:
        print("   n=%6d  x %d..%d  y %d..%d" % (size, bbox[0], bbox[1], bbox[2], bbox[3]))

    eyes = sorted(candidates[:2], key=lambda c: c[1][0])
    if len(eyes) == 2:
        print("\n判定 左眼 x%d..%d y%d..%d | 右眼 x%d..%d y%d..%d" % (
            eyes[0][1][0], eyes[0][1][1], eyes[0][1][2], eyes[0][1][3],
            eyes[1][1][0], eyes[1][1][1], eyes[1][1][2], eyes[1][1][3]))

    # ---- 嘴：脸下半的暗红小弧 ----
    mouth_zone = solid.copy()
    mouth_zone[:fy1 - int(0.30 * (fy1 - fy0)), :] = False
    mouth_zone[fy1 + 1:, :] = False
    mouth_zone[:, :fcx - int(0.25 * fw)] = False
    mouth_zone[:, fcx + int(0.25 * fw) + 1:] = False
    mouth_zone &= (v < 0.72)
    mcomps, _ = runs_label(mouth_zone)
    print("\n嘴部候选:")
    for size, bbox, _ in mcomps[:5]:
        print("   n=%6d  x %d..%d  y %d..%d" % (size, bbox[0], bbox[1], bbox[2], bbox[3]))

    # ---- 呆毛：最上方的头发块 ----
    top_hair = hair.copy()
    top_hair[240:, :] = False
    tcomps, _ = runs_label(top_hair)
    print("\n呆毛候选（y<240 的头发块）:")
    for size, bbox, _ in tcomps[:4]:
        print("   n=%6d  x %d..%d  y %d..%d" % (size, bbox[0], bbox[1], bbox[2], bbox[3]))

    # ---- 调试图 ----
    dbg = im.copy()
    d = ImageDraw.Draw(dbg)
    d.rectangle([fx0, fy0, fx1, fy1], outline=(0, 200, 0), width=3)
    for c in candidates[:2]:
        b = c[1]
        d.rectangle([b[0], b[2], b[1], b[3]], outline=(255, 0, 0), width=2)
    for c in mcomps[:1]:
        b = c[1]
        d.rectangle([b[0], b[2], b[1], b[3]], outline=(0, 120, 255), width=2)
    for c in tcomps[:1]:
        b = c[1]
        d.rectangle([b[0], b[2], b[1], b[3]], outline=(255, 200, 0), width=2)
    os.makedirs(OUTDIR, exist_ok=True)
    dbg.save(os.path.join(OUTDIR, "锚点调试.png"))
    print("\n已存 锚点调试.png")


if __name__ == "__main__":
    main()
