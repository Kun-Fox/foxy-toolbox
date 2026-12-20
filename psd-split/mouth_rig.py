# -*- coding: utf-8 -*-
"""从「原样.psd」+ AI 张嘴下半脸，生成 PSD2Live 能认的「绑定版.psd」。

结构（按 PSD2Live PSD_LAYER_SPEC）：
  脸组 = 脸底(嘴处挖洞) + 口腔组(口腔/口腔底/上牙/舌) + 下唇 + 上唇 + 鼻子
要点：
  * 脸的洞 = 嘴腔形状（硬边，上缘再下收 2px），唇片比洞多盖 4px，
    这样唇一动，露出来的正好是嘴腔，不会有一圈透明的亮边。
  * 闭口时必须与原图逐像素一致：唇片直接取自原合成图。
"""
import sys
from collections import deque

sys.path.insert(0, r"F:\kunfox\Foxy\工具\psd-split")
import numpy as np
from PIL import Image, ImageFilter
from psd_tools import PSDImage

from psdwrite import write_psd_tree

SRC = r"F:\kunfox\Foxy\live2d\拆层\Foxy-拆层-原样.psd"
AI = r"F:\kunfox\Foxy\live2d\拆层\补画-下半脸-张嘴.png"
OUT = r"F:\kunfox\Foxy\live2d\拆层\Foxy-拆层-绑定版.psd"

OX, OY, SZ = 600, 585, 360          # AI 图贴到 1536 画布的位置与缩放
SMILE_Y = 697                       # 原笑线基准，用来切上唇/下唇


def largest_component(mask):
    lab = np.zeros_like(mask, np.int32)
    cur = best_n = best_id = 0
    h, w = mask.shape
    for y0 in range(h):
        row = mask[y0]
        for x0 in range(w):
            if not row[x0] or lab[y0, x0]:
                continue
            cur += 1
            q = deque([(y0, x0)])
            lab[y0, x0] = cur
            n = 0
            while q:
                y, x = q.popleft()
                n += 1
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not lab[ny, nx]:
                        lab[ny, nx] = cur
                        q.append((ny, nx))
            if n > best_n:
                best_n, best_id = n, cur
    return lab == best_id


def main():
    psd = PSDImage.open(SRC)
    W, H = psd.size

    def layer(name):
        l = [x for x in psd if x.name == name][0]
        cv = Image.new("RGBA", psd.size, (0, 0, 0, 0))
        cv.paste(l.topil().convert("RGBA"), (l.bbox[0], l.bbox[1]))
        return np.asarray(cv).copy()

    names = [l.name for l in psd]
    L = {n: layer(n) for n in names}
    comp = np.asarray(psd.composite(force=True).convert("RGBA")).copy()

    # ---- 1. 从 AI 图里取嘴腔 ----
    ai = Image.open(AI).convert("RGB")
    A = np.asarray(ai).astype(np.int16)
    r, g, b = A[..., 0], A[..., 1], A[..., 2]
    v = A.max(axis=2)
    s = v - A.min(axis=2)
    YY, XX = np.mgrid[0:A.shape[0], 0:A.shape[1]]
    roi = (XX >= 370) & (XX <= 630) & (YY >= 245) & (YY <= 430)
    mouthish = roi & (
        ((v < 150) & (r - b > 18))
        | ((v > 228) & (s < 20))
        | ((r - g > 50) & (v > 115) & (v < 200))
    )
    mouthish = np.asarray(
        Image.fromarray((mouthish * 255).astype(np.uint8))
        .filter(ImageFilter.MaxFilter(5))
        .filter(ImageFilter.MinFilter(5))
    ) > 127
    mouthish = largest_component(mouthish)
    core = Image.fromarray((mouthish * 255).astype(np.uint8)) \
        .filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.MinFilter(11))

    hole = np.asarray(core.resize((SZ, SZ), Image.NEAREST)) > 127
        # 洞保持嘴腔原形，边缘由嘴唇多盖 4px 遮住

    small = ai.resize((SZ, SZ), Image.LANCZOS)

    def paste_on(alpha):
        cv = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cv.paste(small.convert("RGBA"), (OX, OY), Image.fromarray(alpha))
        return np.asarray(cv).copy()

    soft = np.asarray(
        Image.fromarray((hole * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7))
    )

    def tinted(mask_img, upper_only=False, tint=None):
        a = np.asarray(mask_img.resize((SZ, SZ), Image.LANCZOS)).astype(np.uint16)
        a = (a * soft.astype(np.uint16)) // 255
        if upper_only:
            rows = np.where(hole.any(axis=1))[0]
            top, bot = rows[0], rows[-1]
            cut = int(top + (bot - top) * 0.45)
            a[cut:, :] = 0
        a = np.clip(a, 0, 255).astype(np.uint8)
        if tint is not None:
            a = np.where(a > 0, tint, a)
        return a

    teeth_src = Image.fromarray(((roi & (v > 228) & (s < 20)) * 255).astype(np.uint8))
    tongue_src = Image.fromarray(((roi & (r - g > 50) & (v > 115) & (v < 200)) * 255).astype(np.uint8))

    hole1536 = np.zeros((H, W), bool)
    hole1536[OY:OY + SZ, OX:OX + SZ] = hole
    cav = paste_on(np.where(hole, 255, 0).astype(np.uint8))
    teeth = paste_on(tinted(teeth_src))
    tongue = paste_on(tinted(tongue_src))
    base = np.zeros_like(comp)
    base[hole1536] = (58, 22, 26, 255)

    # ---- 2. 嘴唇：比洞多盖 4px，并带上原笑线 ----
    lm = np.zeros((H, W), np.uint8)
    lm[OY:OY + SZ, OX:OX + SZ] = np.where(hole, 255, 0)
    lip = np.asarray(Image.fromarray(lm).filter(ImageFilter.MaxFilter(9))) > 127
    lip |= L["mouth"][..., 3] > 0

    face = L["face"].copy()
    face[hole1536] = 0
    yy = np.arange(H)[:, None]
    up = np.zeros_like(comp)
    m = lip & (yy <= SMILE_Y)
    up[m] = comp[m]
    dn = np.zeros_like(comp)
    m = lip & (yy > SMILE_Y)
    dn[m] = comp[m]

    # ---- 3. 头发细分 ----
    fh = L["front hair"].copy()

    def box(x0, y0, x1, y1):
        mm = np.zeros((H, W), bool)
        mm[y0:y1, x0:x1] = True
        return mm

    ah_m = box(480, 140, 1060, 300) & (fh[..., 3] > 0)
    ahoge = np.zeros_like(fh)
    ahoge[ah_m] = fh[ah_m]
    rest = fh.copy()
    rest[ah_m] = 0
    bg_m = box(470, 230, 1060, 640) & (rest[..., 3] > 0)
    bangs = np.zeros_like(rest)
    bangs[bg_m] = rest[bg_m]
    rest2 = rest.copy()
    rest2[bg_m] = 0
    _y, xx2 = np.mgrid[0:H, 0:W]
    sideL = np.zeros_like(rest2)
    k = (rest2[..., 3] > 0) & (xx2 < 800)
    sideL[k] = rest2[k]
    sideR = np.zeros_like(rest2)
    k = (rest2[..., 3] > 0) & (xx2 >= 800)
    sideR[k] = rest2[k]
    bh = L["back hair"]
    bhL = np.zeros_like(bh)
    k = (bh[..., 3] > 0) & (xx2 < 768)
    bhL[k] = bh[k]
    bhR = np.zeros_like(bh)
    k = (bh[..., 3] > 0) & (xx2 >= 768)
    bhR[k] = bh[k]


    # ---- 虹膜拆成 虹膜 / 瞳孔 / 高光 ----
    def iris_split(arr, side):
        a = arr[..., 3] > 0
        rgb = arr[..., :3].astype(np.int16)
        v = rgb.max(axis=2)
        s = v - rgb.min(axis=2)
        pupil = a & (v < 95)
        hi = a & (v > 225) & (s < 24)
        base = a & ~pupil & ~hi
        out = []
        for nm, msk in (("虹膜", base), ("瞳孔", pupil), ("高光", hi)):
            layer = np.zeros_like(arr)
            layer[msk] = arr[msk]
            out.append(("layer", nm + "·" + side, layer))
        return out
    tree = [
        ("group", "后发", [("layer", "后发·左", bhL), ("layer", "后发·右", bhR)]),
        ("group", "身体", [("layer", "手·右", L["handwear-r"]),
                          ("layer", "手·左", L["handwear-l"]),
                          ("layer", "衣服", L["topwear"])]),
        ("group", "狐耳", [("layer", "狐耳·右", L["ears-r"]), ("layer", "狐耳·左", L["ears-l"])]),
        ("group", "脸", [
            ("layer", "脸底", face),
            ("group", "口腔", [("layer", "口腔", cav), ("layer", "口腔底", base),
                              ("layer", "上牙", teeth), ("layer", "舌", tongue)]),
            ("layer", "下唇", dn), ("layer", "上唇", up), ("layer", "鼻子", L["nose"]),
        ]),
        ("group", "眼睛", [
            ("group", "右眼", [("layer", "眼白·右", L["eyewhite-r"])] + iris_split(L["irides-r"], "右")
                              + [("layer", "眉毛·右", L["eyebrow-r"]), ("layer", "睫毛·右", L["eyelash-r"])]),
            ("group", "左眼", [("layer", "眼白·左", L["eyewhite-l"])] + iris_split(L["irides-l"], "左")
                              + [("layer", "眉毛·左", L["eyebrow-l"]), ("layer", "睫毛·左", L["eyelash-l"])]),
        ]),
        ("group", "前发", [("layer", "鬓发·左", sideL), ("layer", "鬓发·右", sideR),
                          ("layer", "刘海", bangs), ("layer", "呆毛", ahoge)]),
    ]
    size = write_psd_tree(OUT, (W, H), tree)

    back = PSDImage.open(OUT)
    c = np.asarray(back.composite(force=True).convert("RGBA")).astype(int)
    df = np.abs(c - comp.astype(int)).max(axis=2)
    print("写出 %s" % OUT)
    print("闭口校验 max=%d  >4=%d   %.2f MB   嘴腔 %d px / 嘴唇 %d px"
          % (df.max(), int((df > 4).sum()), size / 1048576, int(hole1536.sum()), int(lip.sum())))


if __name__ == "__main__":
    main()
