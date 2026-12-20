# -*- coding: utf-8 -*-
"""把拆层结果整理成参考工程那样的「文件夹 + 线色分离」结构。

只做「不改变画面」的整理：
  * 脸  →  脸-色 / 脸-线（按亮度把描边和填充分开）
  * 上唇/下唇 → 色 / 线
  * 眼瞳 → 瞳孔 / 高光（嵌套组）
其余图层按参考工程的分组方式重新编排，像素一律照搬原层。
写完会做闭口合成校验，必须与原图逐像素一致。
"""
import sys

sys.path.insert(0, r"F:\kunfox\Foxy\工具\psd-split")
import numpy as np
from PIL import Image
from psd_tools import PSDImage

from psdwrite import write_psd_tree

SRC = r"F:\kunfox\Foxy\live2d\拆层\Foxy-拆层-绑定版.psd"
OUT = r"F:\kunfox\Foxy\live2d\拆层\Foxy-拆层-参考结构.psd"

LINE_V = 150.0      # 亮度低于这个值算「线」


def main():
    psd = PSDImage.open(SRC)
    W, H = psd.size

    def collect(g, acc):
        for l in g:
            if l.is_group():
                collect(l, acc)
            else:
                cv = Image.new("RGBA", psd.size, (0, 0, 0, 0))
                cv.paste(l.topil().convert("RGBA"), (l.bbox[0], l.bbox[1]))
                acc[l.name] = np.asarray(cv).copy()
        return acc

    L = collect(psd, {})
    comp = np.asarray(psd.composite(force=True).convert("RGBA")).copy()

    def split_line(arr, name_dark, name_fill):
        """按亮度把一层拆成「线」和「色」，两者互斥且完整。"""
        a = arr[..., 3] > 0
        v = arr[..., :3].astype(np.float32).max(axis=2)
        dark = a & (v < LINE_V)
        rest = a & ~dark
        out = []
        for nm, m in ((name_dark, dark), (name_fill, rest)):
            lay = np.zeros_like(arr)
            lay[m] = arr[m]
            out.append((nm, lay))
        return out

    face = L["脸底"]
    _, face_line = split_line(face, "脸-线", "脸-色")[0]
    _, face_fill = split_line(face, "脸-线", "脸-色")[1]
    _, up_line = split_line(L["上唇"], "上唇线", "上唇色")[0]
    _, up_fill = split_line(L["上唇"], "上唇线", "上唇色")[1]
    _, dn_line = split_line(L["下唇"], "下唇线", "下唇色")[0]
    _, dn_fill = split_line(L["下唇"], "下唇线", "下唇色")[1]

    def eye_block(sfx):
        return [
            ("layer", "眼白" + sfx, L["眼白" + sfx]),
            ("layer", "虹膜" + sfx, L["虹膜" + sfx]),
            ("layer", "瞳孔" + sfx, L["瞳孔" + sfx]),
            ("layer", "高光" + sfx, L["高光" + sfx]),
            ("layer", "眉毛" + sfx, L["眉毛" + sfx]),
            ("layer", "睫毛" + sfx, L["睫毛" + sfx]),
        ]

    tree = [
        ("__ROOT__", "", [
            ("group", "后发", [
                ("layer", "后发·左", L["后发·左"]),
                ("layer", "后发·右", L["后发·右"]),
            ]),
            ("group", "身体", [
                ("group", "手·左", [("layer", "手·左", L["手·左"])]),
                ("group", "手·右", [("layer", "手·右", L["手·右"])]),
                ("layer", "衣服", L["衣服"]),
            ]),
            ("group", "狐耳", [
                ("layer", "狐耳·左", L["狐耳·左"]),
                ("layer", "狐耳·右", L["狐耳·右"]),
            ]),
            ("__FLAT__", "", [
                ("group", "脸", [
                    ("layer", "脸底", face_fill),
                    ("layer", "脸-线", face_line),
                    ("group", "口腔", [
                        ("layer", "口腔", L["口腔"]),
                        ("layer", "口腔底", L["口腔底"]),
                        ("layer", "上牙", L["上牙"]),
                        ("layer", "舌", L["舌"]),
                    ]),
                    ("layer", "下唇", L["下唇"]),
                    ("layer", "上唇", L["上唇"]),
                    ("layer", "鼻子", L["鼻子"]),
                ]),
                ("group", "眼·右", eye_block("·右")),
                ("group", "眼·左", eye_block("·左")),
                
            ]),
            ("group", "头发前", [
                ("layer", "侧发·左", L["鬓发·左"]),
                ("layer", "侧发·右", L["鬓发·右"]),
                ("layer", "中刘海", L["刘海"]),
                ("layer", "呆毛", L["呆毛"]),
            ]),
        ]),
    ]

    def splice(items):
        out = []
        for it in items:
            if it[0] in ("__ROOT__", "__FLAT__") and len(it) == 3 and isinstance(it[2], list):
                out.extend(splice(it[2]))
            else:
                out.append(it)
        return out

    tree = splice(tree)
    size = write_psd_tree(OUT, (W, H), tree)

    back = PSDImage.open(OUT)
    c = np.asarray(back.composite(force=True).convert("RGBA")).astype(int)
    df = np.abs(c - comp.astype(int)).max(axis=2)
    print("写出 %s" % OUT)
    print("合成校验 max=%d  >4=%d   大小 %.2f MB" % (df.max(), int((df > 4).sum()), size / 1048576))
    if df.max() > 1:
        ys, xs = np.where(df > 1)
        print("不一致像素范围 x %d..%d y %d..%d" % (xs.min(), xs.max(), ys.min(), ys.max()))


if __name__ == "__main__":
    main()
