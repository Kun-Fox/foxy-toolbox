# -*- coding: utf-8 -*-
"""极简 PSD 写入器：只支持 8 位 RGBA、无压缩（compression=0）。
足够 Cubism / Photoshop 打开并逐层编辑，不依赖第三方库。

用法:
    write_psd("out.psd", (w, h), [(name, rgba_array), ...])        # 平铺，从下到上
    write_psd_tree("out.psd", (w, h), [
        ("layer", "后发", arr),
        ("group", "身体", [
            ("layer", "衣服", arr2),
            ("group", "嘴", [("layer", "嘴内", a3)]),
        ]),
    ])                                                             # 带图层组，从下到上
"""
import struct
import numpy as np

LSCT_OPEN = 1      # 展开的组
LSCT_DIVIDER = 3   # 组结束（包围段分隔符）
DIVIDER_NAME = "</图层组>"


def _pascal_name(name):
    """ASCII 兜底名：非 ASCII 字符替换成 '?'，用于不认 unicode 的旧软件。"""
    raw = "".join(c if 32 <= ord(c) < 127 else "?" for c in name).encode("ascii")
    if len(raw) > 255:
        raw = raw[:255]
    data = bytes([len(raw)]) + raw
    pad = (4 - (len(data) % 4)) % 4
    return data + b"\x00" * pad


def _luni_block(name):
    """'luni' 附加层信息：Unicode 层名（UTF-16BE），Photoshop 优先用它显示。"""
    txt = name.encode("utf-16-be")
    count = len(name)
    body = struct.pack(">I", count) + txt
    if len(body) % 2:
        body += b"\x00"
    return b"8BIM" + b"luni" + struct.pack(">I", len(body)) + body


def _lsct_block(kind):
    """'lsct' 附加层信息：文件夹与分隔符的标记。"""
    body = struct.pack(">I", kind)
    return b"8BIM" + b"lsct" + struct.pack(">I", len(body)) + body


def _layer_record(name, t, l, b, r_, nchan, chans_len, blend, extra_blocks):
    rec = bytearray()
    rec += struct.pack(">iiii", t, l, b, r_)          # top, left, bottom, right
    rec += struct.pack(">H", nchan)
    for cid, ln in chans_len:
        rec += struct.pack(">hI", cid, ln)
    rec += b"8BIM" + blend
    rec += struct.pack(">BBBB", 255, 0, 0x00, 0)      # opacity, clipping, flags, filler
    extra = bytearray()
    extra += struct.pack(">I", 0)                     # layer mask
    extra += struct.pack(">I", 0)                     # blending ranges
    extra += _pascal_name(name)
    extra += _luni_block(name)
    for blk in extra_blocks:
        extra += blk
    rec += struct.pack(">I", len(extra)) + extra
    return bytes(rec)


def _flatten(tree):
    """把嵌套结构摊平成 PSD 的层记录序列（从下到上），同时给出用于合成的像素层。"""
    records = []      # [(kind, name, payload)]  kind: 'pix' | 'open' | 'divider'
    pixels = []       # [(name, arr)] 仅像素层，按从下到上

    def walk(items):
        for item in items:
            if item[0] == "group":
                _, gname, children = item
                records.append(("divider", DIVIDER_NAME, None))
                walk(children)
                records.append(("open", gname, None))
            else:
                _, lname, arr = item
                records.append(("pix", lname, arr))
                pixels.append((lname, arr))

    walk(tree)
    return records, pixels


def write_psd_tree(path, size, tree):
    w, h = size
    records, pixels = _flatten(tree)
    n = len(records)
    if n == 0 or n > 32000:
        raise ValueError("层数不合法: %d" % n)

    recs = bytearray()
    chans = bytearray()

    for kind, name, arr in records:
        if kind == "divider":
            recs += _layer_record(name, 0, 0, 0, 0, 4,
                                  [(0, 2), (1, 2), (2, 2), (-1, 2)],
                                  b"pass", [_lsct_block(LSCT_DIVIDER)])
            for _ in range(4):
                chans += struct.pack(">H", 0)          # 空通道
            continue
        if kind == "open":
            recs += _layer_record(name, 0, 0, 0, 0, 4,
                                  [(0, 2), (1, 2), (2, 2), (-1, 2)],
                                  b"pass", [_lsct_block(LSCT_OPEN)])
            for _ in range(4):
                chans += struct.pack(">H", 0)
            continue

        a = np.ascontiguousarray(arr)
        assert a.shape == (h, w, 4), "层 %s 尺寸 %r 与画布 (%d,%d) 不符" % (name, a.shape, w, h)
        ys, xs = np.where(a[..., 3] > 0)
        if len(ys) == 0:
            t = l = 0
            b = r_ = 1
        else:
            t, b = int(ys.min()), int(ys.max()) + 1
            l, r_ = int(xs.min()), int(xs.max()) + 1
        tile = a[t:b, l:r_]
        th, tw = tile.shape[:2]
        alpha_has = bool((tile[..., 3] != 255).any())
        chans_i = [(0, tile[..., 0]), (1, tile[..., 1]), (2, tile[..., 2])]
        if alpha_has:
            chans_i.append((-1, tile[..., 3]))
        recs += _layer_record(name, t, l, b, r_, len(chans_i),
                              [(cid, 2 + th * tw) for cid, _ in chans_i],
                              b"norm", [])
        for cid, data in chans_i:
            chans += struct.pack(">H", 0)              # raw
            chans += data.tobytes()

    body = struct.pack(">h", -n) + bytes(recs) + bytes(chans)
    layer_info = struct.pack(">I", len(body)) + body
    layer_and_mask = layer_info + struct.pack(">I", 0)
    out = bytearray()
    out += b"8BPS" + struct.pack(">H", 1) + b"\x00" * 6
    out += struct.pack(">H", 4) + struct.pack(">I", h) + struct.pack(">I", w)
    out += struct.pack(">H", 8) + struct.pack(">H", 3)
    out += struct.pack(">I", 0) + struct.pack(">I", 0)
    out += struct.pack(">I", len(layer_and_mask)) + layer_and_mask

    comp = np.zeros((h, w, 4), np.float64)
    for name, arr in pixels:
        src = arr.astype(np.float64) / 255.0
        sa = src[..., 3:4]
        da = comp[..., 3:4]
        oa = sa + da * (1 - sa)
        with np.errstate(divide="ignore", invalid="ignore"):
            col = np.where(oa > 1e-6,
                           (src[..., :3] * sa + comp[..., :3] * da * (1 - sa)) / np.maximum(oa, 1e-6),
                           0.0)
        comp[..., :3] = col
        comp[..., 3:4] = oa
    comp8 = np.clip(comp * 255.0 + 0.5, 0, 255).astype(np.uint8)
    flat = comp8.reshape(h * w, 4).T
    out += struct.pack(">H", 0)
    for c in range(4):
        out += flat[c].tobytes()

    with open(path, "wb") as f:
        f.write(bytes(out))
    return len(out)


def write_psd(path, size, layers):
    """兼容旧接口：layers 是无嵌套的 [(name, arr)]，从下到上。"""
    tree = [("layer", name, arr) for name, arr in layers]
    return write_psd_tree(path, size, tree)
