# -*- coding: utf-8 -*-
"""把净化后的半身立绘拆成 Live2D 用的图层。

输出（都写到 OUTDIR）：
  - 分层预览.png   各层染色叠加，用来看切割边界
  - 分层总览.jpg    每层单独一张缩略图
  - 移动测试.jpg    把几个部件挪开，检查底下会不会露洞
  - Foxy-拆层.psd   给 Cubism 用的 16 层 PSD
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from classify import hsv_arrays
from psdwrite import write_psd

SRC = r"F:\kunfox\Foxy\live2d\261129透明-净化.png"
OUTDIR = r"F:\kunfox\Foxy\live2d\拆层"
W, H = 1024, 1536

# ---- 几何锚点（看网格图量的，画布 1024x1536，格 50px）----
AHOGE = (413, 148, 592, 264)
EAR_L = (196, 150, 402, 405)
EAR_R = (622, 150, 828, 405)
BANGS = (300, 295, 730, 640)      # 刘海 + 贴脸的碎发
SIDE_L = (322, 600, 412, 1250)    # 胸前那缕长发（左）
SIDE_R = (612, 600, 702, 1250)    # 胸前那缕长发（右）
EYE_L = (368, 532, 486, 638)
EYE_R = (560, 532, 678, 638)
MOUTH = (472, 668, 540, 706)
FACE = (330, 495, 700, 770)
NECK = (432, 762, 604, 814)
CHIN_Y = 768
BODY_TOP = 786
WAIST_Y = 1292        # 裙腰位置：以上是上衣，以下是下装（psd2live 要求拆开）

# 层名按 PSD2Live 的 PSD_LAYER_SPEC 命名（中文标签可被识别）
# 顺序 = 从上到下；瞳孔必须在眼白之上，否则移瞳孔时会被眼白裁掉。
LAYER_ORDER = ["瞳孔(左)", "眼白(左)", "瞳孔(右)", "眼白(右)", "嘴", "前发-呆毛",
               "耳(左)", "耳(右)", "前发", "侧发(左)", "侧发(右)",
               "脸", "脖子", "上衣", "下装", "后发"]


def box_mask(shape, box):
    x0, y0, x1, y1 = box
    m = np.zeros(shape, bool)
    m[max(0, y0):y1, max(0, x0):x1] = True
    return m


def dilate(mask, r=2):
    img = Image.fromarray((mask * 255).astype(np.uint8))
    return np.asarray(img.filter(ImageFilter.MaxFilter(2 * r + 1))) > 0


def _box3(rgb_f, mask):
    """3x3 邻域求和（只累加 mask 内），返回 (颜色和, 权重和)。"""
    hh, ww = mask.shape
    p = np.pad(rgb_f * mask[..., None], ((1, 1), (1, 1), (0, 0)))
    pw = np.pad(mask.astype(np.float64), 1)
    acc = np.zeros_like(rgb_f)
    wacc = np.zeros((hh, ww), np.float64)
    for dy in range(3):
        for dx in range(3):
            acc += p[dy:dy + hh, dx:dx + ww]
            wacc += pw[dy:dy + hh, dx:dx + ww]
    return acc, wacc


def bleed(rgbu8, mask, steps=4):
    """把 mask 内的颜色向外扩 steps 像素（alpha 不变），用于纹理边缘 padding。

    这样外扩环里是"本层自己的颜色"，Cubism 缩放/双线性采样时不会取到邻居图层的
    白衬衫或深色线，避免边缘渗色/毛边。
    """
    col = mask.astype(np.float64)[..., None] * rgbu8.astype(np.float64)
    known = mask.copy()
    for _ in range(steps):
        s, w = _box3(col, known)
        fill = (~known) & (w > 0)
        if not fill.any():
            break
        col[fill] = s[fill] / w[fill][:, None]
        known |= fill
    return np.clip(col, 0, 255).astype(np.uint8), known


def main():
    im = Image.open(SRC).convert("RGBA")
    a = np.asarray(im).astype(np.uint8)
    rgbu8 = a[..., :3]
    rgb = a[..., :3].astype(np.float64)
    alpha = a[..., 3]
    solid = alpha > 8
    h, s, v = hsv_arrays(rgb)

    skin = (h >= 5) & (h <= 42) & (s >= 0.08) & (s <= 0.48) & (v > 0.70) & solid
    hair = (((h >= 295) | (h <= 22)) & (s >= 0.10) & (s <= 0.58) &
            (v >= 0.15) & (v <= 0.74) & solid)
    white_fur = (s < 0.20) & (v > 0.72) & solid       # 耳内白毛（奶油白，比衬衫暗）

    claimed = np.zeros((H, W), bool)
    masks = {}
    ygrid = np.arange(H)[:, None]

    def take(name, mask):
        m = mask & ~claimed
        claimed[...] |= m
        masks[name] = m

    # 眼睛最先取，否则虹膜会被当成头发吞进前发
    for tag, box in (("左", EYE_L), ("右", EYE_R)):
        bm = box_mask((H, W), box) & solid
        take("眼白(%s)" % tag, bm & (v > 0.62))
        take("瞳孔(%s)" % tag, bm & (v <= 0.62))
    take("嘴", box_mask((H, W), MOUTH) & solid & (v < 0.70))
    take("前发-呆毛", hair & box_mask((H, W), AHOGE))
    # 耳朵整块拿走（含耳内白毛），否则白毛会留在底图上、耳朵一动就撕开
    take("耳(左)", solid & box_mask((H, W), EAR_L) & ~box_mask((H, W), AHOGE))
    take("耳(右)", solid & box_mask((H, W), EAR_R) & ~box_mask((H, W), AHOGE))
    take("前发", hair & box_mask((H, W), BANGS))
    take("侧发(左)", hair & box_mask((H, W), SIDE_L))
    take("侧发(右)", hair & box_mask((H, W), SIDE_R))
    face_box = box_mask((H, W), FACE) & (ygrid < CHIN_Y)
    take("脸", skin & face_box)
    take("脖子", skin & box_mask((H, W), NECK))
    body = solid & (ygrid >= BODY_TOP) & ~hair
    take("上衣", body & (ygrid < WAIST_Y))
    take("下装", body & (ygrid >= WAIST_Y))
    take("后发", hair)

    # ---- 没归属的碎点就近并入相邻层，别落到最底层 ----
    left = solid & ~claimed
    n_left0 = int(left.sum())
    for _ in range(60):
        if not left.any():
            break
        frontier = dilate(claimed, 1) & ~claimed
        if not frontier.any():
            break
        for name in LAYER_ORDER:
            grab = frontier & dilate(masks[name], 2) & ~claimed
            if grab.any():
                masks[name] |= grab
                claimed |= grab
        left = solid & ~claimed

    # ---- 每层导出：硬掩膜取原像素，向外只做"自身颜色 bleed"，绝不取邻居像素 ----
    # 旧做法是 dilate(mask, 2) 拿邻居的像素当接缝余量，于是发丝层边缘带了一圈白衬衫：
    # 实测 侧发左 外扩环 5378 px 的亮度 >200 占比 49.5%，而本体是 0% —— 这就是"毛边"。
    # 现在外扩环只填本层自己的边缘色、alpha 保持 0：PSD 里看不见，但 Cubism 双线性
    # 采样/缩放时取到的是发色而不是白色，不会渗出白边。（对应 marko-inochi2d 的
    # diagnose-grain 思路：先怀疑相邻层 RGBA，再逐层隐藏定位。）
    expanded = [(name, masks[name]) for name in LAYER_ORDER]
    occupied = np.zeros((H, W), bool)
    for name, m in expanded:
        occupied |= m
    rest = solid & ~occupied

    out_layers = []
    for name, m in expanded:
        px = np.zeros((H, W, 4), np.uint8)
        rgb_bled, _ = bleed(rgbu8, m & solid, steps=10)
        px[..., :3] = rgb_bled
        px[m, 3] = a[m, 3]
        out_layers.append((name, px, m))

    # ---- 毛边自检：外扩环里现在应该是本层颜色，不是邻居的 ----
    for probe in ("侧发(左)", "后发", "前发"):
        m = dict((n, mm) for n, _, mm in [(x[0], x[1], x[2]) for x in out_layers])[probe]
        ring = dilate(m, 2) & ~m & solid
        if ring.any():
            rr = dict((x[0], x[1]) for x in out_layers)[probe][..., :3][ring].astype(float)
            body = dict((x[0], x[1]) for x in out_layers)[probe][..., :3][m].astype(float)
            print("毛边自检 %-6s 环 %5d px  环均色 (%.0f,%.0f,%.0f) 亮>200 %.1f%%  |  本体均色 (%.0f,%.0f,%.0f) 亮>200 %.1f%%" % (
                probe, ring.sum(), *rr.mean(axis=0), (rr.max(axis=1) > 200).mean() * 100,
                *body.mean(axis=0), (body.max(axis=1) > 200).mean() * 100))

    # ---- 底图（补全层）----
    # 不在底下复制一份原图（否则部件一动就会露出"鬼影"），只用模糊底色占位，
    # 让部件被移开后看到的是相近的肤色/发色，而不是一片空洞。
    blurred = im.convert("RGB").filter(ImageFilter.GaussianBlur(28))
    base = np.zeros((H, W, 4), np.uint8)
    base[..., :3] = np.asarray(blurred)
    covered_opaque = np.zeros((H, W), bool)
    covered_any = np.zeros((H, W), bool)
    for name, px, m in out_layers:
        covered_any |= (px[..., 3] > 0)
        covered_opaque |= (px[..., 3] == 255)
    base[covered_opaque, 3] = 255
    restmask = solid & ~covered_any
    base[restmask] = a[restmask]
    base[~solid] = 0

    # ---- 染色预览 ----
    palette = [(255, 90, 90), (255, 160, 60), (255, 220, 60), (120, 220, 90),
               (60, 220, 200), (80, 160, 255), (160, 120, 255), (230, 90, 200),
               (200, 200, 200), (255, 130, 170), (130, 255, 160), (255, 200, 130),
               (150, 200, 120), (120, 200, 255), (200, 160, 255)]
    prev = a.astype(np.float64).copy()
    prev[..., :3] *= 0.35
    for i, (name, m) in enumerate(expanded):
        c = palette[i % len(palette)]
        prev[..., :3][m] = np.array(c) * 0.85
    Image.fromarray(np.clip(prev, 0, 255).astype(np.uint8)).save(
        os.path.join(OUTDIR, "分层预览.png"))

    # ---- 合成校验 ----
    comp = np.zeros((H, W, 4), np.float64)
    for name, px in [("底图", base)] + [(n, p) for n, p, _ in out_layers]:
        src = px.astype(np.float64) / 255.0
        sa = src[..., 3:4]
        da = comp[..., 3:4]
        oa = sa + da * (1 - sa)
        comp[..., :3] = np.where(oa > 1e-6,
                                 (src[..., :3] * sa + comp[..., :3] * da * (1 - sa)) / np.maximum(oa, 1e-6), 0.0)
        comp[..., 3:4] = oa
    comp8 = np.clip(comp * 255.0 + 0.5, 0, 255).astype(np.uint8)
    diff = np.abs(comp8[solid].astype(int) - a[solid].astype(int))
    print("合成校验（只在人物像素上比）:")
    print("  最大通道差 = %d" % diff.max())
    print("  平均通道差 = %.3f" % diff.mean())
    print("  差 > 4 的像素 = %d (%.4f%%)" % ((diff.max(axis=1) > 4).sum(),
                                            (diff.max(axis=1) > 4).sum() * 100 / solid.sum()))

    # ---- 写 PSD（底图在最下）----
    psd_layers = [("底图", base)] + [(n, p) for n, p, _ in reversed(out_layers)]
    path = os.path.join(OUTDIR, "Foxy-拆层.psd")
    size = write_psd(path, (W, H), psd_layers)
    print("\nPSD: %s  (%.2f MB, %d 层)" % (path, size / 1048576, len(psd_layers)))

    print("\n各层像素数:")
    for name, m in expanded:
        ys, xs = np.where(m)
        print("  %-8s %7d  x %4d..%4d  y %4d..%4d" % (
            name, m.sum(), xs.min(), xs.max(), ys.min(), ys.max()))
    print("  %-8s %7d  未归属（落在底图上）" % ("(剩余)", rest.sum()))
    print("  %-8s %7d  一开始没归属、后被就近并入各层" % ("(并入)", n_left0 - int(left.sum())))


if __name__ == "__main__":
    main()
