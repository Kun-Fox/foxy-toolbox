# -*- coding: utf-8 -*-
"""把「参考结构」整回 PSD2Live 规范粒度：只做必要重命名与合并，不做手工细分。

依据 Auto_Vtb / PSD2Live 的 PSD_LAYER_SPEC：
  - back hair / front hair 各一层（工具按连通域分束、按 min(w,h) 缩放物理）
  - irides 一层 = 虹膜+瞳孔+高光（果冻眼与剪切蒙版由工具生成）
  - eyelash 仅上睫毛
  - mouth = 最大张口；tooth-t / tooth-b / tongue 会被 mouth 剪切
层序严格沿用源工程，保证合成零差异。
"""
import sys
sys.path.insert(0, r"F:\kunfox\Foxy\工具\psd-split")
import numpy as np
from PIL import Image
from psd_tools import PSDImage
from psdwrite import write_psd_tree

SRC = r"F:\kunfox\Foxy\live2d\拆层\Foxy-拆层-参考结构.psd"
OUT = r"F:\kunfox\Foxy\live2d\拆层\Foxy-拆层-规范版.psd"

psd = PSDImage.open(SRC)
W, H = psd.size


def raster(node):
    im = node.topil()
    cv = Image.new("RGBA", psd.size, (0, 0, 0, 0))
    if im is None or node.bbox is None:
        return np.asarray(cv)
    cv.paste(im.convert("RGBA"), (node.bbox[0], node.bbox[1]))
    return np.asarray(cv)


flat = {}          # 路径 → 数组
order = []         # 源工程的层序（下→上）


def walk(node, prefix=""):
    for c in node:
        p = prefix + c.name
        if getattr(c, "kind", "pixel") == "group":
            walk(c, p + "/")
        else:
            flat[p] = raster(c)
            order.append(p)


walk(psd)


def union(paths, label):
    acc = Image.new("RGBA", psd.size, (0, 0, 0, 0))
    for p in paths:
        assert p in flat, "缺层: %s（可用: %s）" % (p, list(flat)[:5])
        acc.alpha_composite(Image.fromarray(flat[p]))
    return np.asarray(acc), label


# 源路径 → 规范标签（沿源层序，合并项取并集后放在并集最底层位置）
PLAN = [
    (["后发/后发·左", "后发/后发·右"], "back hair"),
    (["身体/手·左/手·左"], "handwear-r"),
    (["身体/手·右/手·右"], "handwear-l"),
    (["身体/衣服"], "topwear"),
    (["狐耳/狐耳·左"], "ears-r"),
    (["狐耳/狐耳·右"], "ears-l"),
    (["脸/脸底", "脸/脸-线"], "face"),
    # 我们的「最大张口图」质量不够（AI 补的嘴比原笑线大、压不回细节），
    # 所以退回「唇 / 腔 / 牙 / 舌」分开的写法，闭口态才与原图一致
    (["脸/口腔/口腔"], "mouth"),
    (["脸/口腔/口腔底"], "口腔底"),
    (["脸/口腔/上牙"], "上牙"),
    (["脸/口腔/舌"], "舌"),
    (["脸/下唇"], "下唇"),
    (["脸/上唇"], "上唇"),
    (["脸/鼻子"], "nose"),
    (["眼·右/眼白·右"], "eyewhite-r"),
    (["眼·右/虹膜·右", "眼·右/瞳孔·右", "眼·右/高光·右"], "irides-r"),
    (["眼·右/眉毛·右"], "eyebrow-r"),
    (["眼·右/睫毛·右"], "eyelash-r"),
    (["眼·左/眼白·左"], "eyewhite-l"),
    (["眼·左/虹膜·左", "眼·左/瞳孔·左", "眼·左/高光·左"], "irides-l"),
    (["眼·左/眉毛·左"], "eyebrow-l"),
    (["眼·左/睫毛·左"], "eyelash-l"),
    (["头发前/侧发·左", "头发前/侧发·右", "头发前/中刘海", "头发前/呆毛"], "front hair"),
]

tree = []
for paths, label in PLAN:
    arr, _ = union(paths, label)
    tree.append(("layer", label, arr))

size = write_psd_tree(OUT, (W, H), tree)
print("写出 %.2f MB，%d 层" % (size / 1048576, len(tree)))

back_psd = PSDImage.open(OUT)
comp = np.asarray(back_psd.composite(force=True).convert("RGBA")).astype(int)
base = np.asarray(psd.composite(force=True).convert("RGBA")).astype(int)
d = np.abs(comp - base).max(axis=2)
print("合成校验 max=%d  >4=%d" % (d.max(), int((d > 4).sum())))
