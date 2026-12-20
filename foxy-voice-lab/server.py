import asyncio
import json
import os
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import edge_tts

BASE = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = int(os.environ.get("FOXY_VOICE_PORT", "7788"))
VOICES = {
    "zh-CN-XiaoyiNeural": "Xiaoyi · 年轻甜",
    "zh-CN-XiaoxiaoNeural": "Xiaoxiao · 自然全能",
    "zh-CN-XiaohanNeural": "Xiaohan · 温柔姐姐",
    "zh-CN-XiaomoNeural": "Xiaomo · 成熟",
    "zh-CN-XiaomengNeural": "Xiaomeng · 可爱",
}


def clamp(value, low, high):
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        number = 0
    return max(low, min(high, number))


def signed(value, unit):
    return f"{value:+d}{unit}"


class Handler(BaseHTTPRequestHandler):
    server_version = "FoxyVoiceLab/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = (BASE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/voices":
            self.send_json(200, {"voices": VOICES, "default": "zh-CN-XiaoyiNeural"})
            return
        if self.path == "/api/health":
            self.send_json(200, {"ok": True, "voice": "edge-tts", "port": PORT})
            return
        self.send_json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if self.path != "/api/tts":
            self.send_json(404, {"ok": False, "error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 20000:
                raise ValueError("请求体为空或过大")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            text = str(payload.get("text", "")).strip()
            if not text:
                raise ValueError("先写一句话")
            if len(text) > 800:
                raise ValueError("一次最多 800 字")
            voice = str(payload.get("voice", "zh-CN-XiaoyiNeural"))
            if voice not in VOICES:
                raise ValueError("不支持的音色")
            rate = clamp(payload.get("rate", 5), -50, 50)
            pitch = clamp(payload.get("pitch", 2), -20, 20)
            volume = clamp(payload.get("volume", 0), -50, 50)

            communicate = edge_tts.Communicate(
                text,
                voice,
                rate=signed(rate, "%"),
                pitch=signed(pitch, "Hz"),
                volume=signed(volume, "%"),
            )
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as handle:
                path = handle.name
            try:
                asyncio.run(communicate.save(path))
                audio = Path(path).read_bytes()
            finally:
                Path(path).unlink(missing_ok=True)
            if not audio:
                raise RuntimeError("Edge TTS 没有返回音频")

            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(audio)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Foxy-Voice", voice)
            self.send_header("X-Foxy-Rate", str(rate))
            self.send_header("X-Foxy-Pitch", str(pitch))
            self.send_header("X-Foxy-Volume", str(volume))
            self.end_headers()
            self.wfile.write(audio)
        except Exception as error:
            self.send_json(500, {"ok": False, "error": str(error)})


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}"
    print(f"Foxy Voice Lab: {url}")
    print("Ctrl+C 停止")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
