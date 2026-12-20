# -*- coding: utf-8 -*-
"""调用 ModelScope 上 See-through 的公开 Gradio 演示，把一张立绘拆成分层 PSD。

用法：
    python seethrough_client.py <输入图片> [分辨率]

产物落在同目录的 out/ 下：seethrough_<分辨率>.psd 与 preview_*.png
"""
import json
import os
import sys
import time
import urllib.request
import urllib.parse
import urllib.error

BASE = "https://ljsabc-see-through.ms.show"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def _post_multipart(url, field, filename, data, ctype):
    boundary = "----dsh" + str(int(time.time() * 1000))
    body = b""
    body += ("--%s\r\n" % boundary).encode()
    body += ('Content-Disposition: form-data; name="%s"; filename="%s"\r\n' % (field, filename)).encode()
    body += ("Content-Type: %s\r\n\r\n" % ctype).encode()
    body += data + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "multipart/form-data; boundary=%s" % boundary)
    req.add_header("User-Agent", UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_json(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read().decode("utf-8")


def _stream_events(url, timeout=900):
    """Gradio 的 SSE：逐行读，收集 data: 行。"""
    req = urllib.request.Request(url)
    req.add_header("User-Agent", UA)
    req.add_header("Accept", "text/event-stream")
    out = []
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("event:"):
                out.append(("event", line[6:].strip()))
            elif line.startswith("data:"):
                out.append(("data", line[5:].strip()))
    return out


def main():
    src = sys.argv[1]
    res = int(sys.argv[2]) if len(sys.argv) > 2 else 1024
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    os.makedirs(outdir, exist_ok=True)

    with open(src, "rb") as f:
        data = f.read()
    print("[1/4] 上传 %s (%.1f KB)" % (os.path.basename(src), len(data) / 1024))
    up = _post_multipart(BASE + "/gradio_api/upload", "files", os.path.basename(src), data, "image/png")
    remote = up[0]
    print("     服务器路径:", remote)

    payload = {"data": [
        {"path": remote, "meta": {"_type": "gradio.FileData"}, "orig_name": os.path.basename(src)},
        res, 42, False,
    ]}
    print("[2/4] 提交推理 分辨率=%d 种子=42 tblr_split=False" % res)
    event_id = _post_json(BASE + "/gradio_api/call/inference", payload).strip()
    print("     event_id:", event_id)

    print("[3/4] 等待结果（通常 2~5 分钟，最多等 15 分钟）")
    t0 = time.time()
    events = _stream_events("%s/gradio_api/call/inference/%s" % (BASE, event_id))
    print("     耗时 %.0f 秒，收到 %d 条事件" % (time.time() - t0, len(events)))

    err = [d for k, d in events if k == "event" and d == "error"]
    if err:
        print("     !! 推理报错:", [d for k, d in events if k == "data"][:2])
    datas = [d for k, d in events if k == "data"]
    if not datas:
        print("     没有数据返回")
        return 1
    result = json.loads(datas[-1])
    print("     返回结构:", type(result).__name__, len(result) if isinstance(result, list) else "")

    def save_file(obj, name):
        path = obj.get("path") if isinstance(obj, dict) else obj
        url = None
        if isinstance(obj, dict):
            url = obj.get("url")
        if url and url.startswith("http"):
            target = os.path.join(outdir, name)
            req = urllib.request.Request(url)
            req.add_header("User-Agent", UA)
            with urllib.request.urlopen(req, timeout=300) as r, open(target, "wb") as f:
                f.write(r.read())
            print("     下载 %s -> %s (%.1f KB)" % (url[:60], target, os.path.getsize(target) / 1024))
            return target
        # 服务器本地路径，尝试从 /gradio_api/file= 拉
        if path:
            target = os.path.join(outdir, name)
            u = BASE + "/gradio_api/file=" + urllib.parse.quote(path)
            req = urllib.request.Request(u)
            req.add_header("User-Agent", UA)
            with urllib.request.urlopen(req, timeout=300) as r, open(target, "wb") as f:
                f.write(r.read())
            print("     下载 %s -> %s (%.1f KB)" % (u[:60], target, os.path.getsize(target) / 1024))
            return target
        print("     无法识别返回对象:", str(obj)[:200])
        return None

    psd = save_file(result[0], "seethrough_%d.psd" % res)
    previews = result[1] if len(result) > 1 else []
    print("[4/4] 预览图层 %d 个" % len(previews))
    for i, p in enumerate(previews[:40]):
        save_file(p, "preview_%02d.png" % i)
    print("完成:", psd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
