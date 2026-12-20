import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import xml.sax.saxutils as saxutils
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = int(os.environ.get("FOXY_VOICE_STUDIO_PORT", "7789"))
DEFAULT_REGION = os.environ.get("AZURE_SPEECH_REGION", "eastasia")
AZURE_KEY = os.environ.get("AZURE_SPEECH_KEY", "").strip()
DEFAULT_GPT_URL = os.environ.get("FOXY_GPT_URL", "http://127.0.0.1:9880")
DATASET_DIR = Path(
    os.environ.get(
        "FOXY_DATASET_DIR",
        r"D:\Documents\deepseek-harness\default-workspace\foxy-dataset\dataset\wav48",
    )
)
AUDITION_DIR = Path(
    os.environ.get(
        "FOXY_AUDITION_DIR",
        r"D:\Documents\deepseek-harness\default-workspace\foxy-audition\gpt",
    )
)

VOICES = {
    "zh-CN-XiaoyiNeural": {
        "label": "晓伊 · 年轻甜",
        "styles": ["general", "affectionate", "cheerful", "gentle", "embarrassed", "serious", "sad", "angry", "fearful", "disgruntled"],
    },
    "zh-CN-XiaomoNeural": {
        "label": "晓墨 · 成熟",
        "styles": ["general", "affectionate", "angry", "calm", "cheerful", "disgruntled", "fearful", "gentle", "sad", "serious"],
    },
    "zh-CN-XiaoxiaoNeural": {
        "label": "晓晓 · 自然全能",
        "styles": ["general", "affectionate", "angry", "assistant", "calm", "chat", "cheerful", "customerservice", "disgruntled", "fearful", "friendly", "gentle", "lyrical", "newscast", "sad", "serious", "sorry", "whispering"],
    },
    "zh-CN-XiaohanNeural": {
        "label": "晓涵 · 温柔姐姐",
        "styles": ["general", "affectionate", "calm", "cheerful", "disgruntled", "fearful", "gentle", "sad", "serious"],
    },
}

ROLES = ["", "YoungAdultFemale", "OlderAdultFemale", "Girl", "Boy", "YoungAdultMale", "OlderAdultMale"]

STYLE_LABELS = {
    "general": "自然",
    "affectionate": "撒娇",
    "cheerful": "开心",
    "gentle": "温柔",
    "embarrassed": "害羞",
    "serious": "认真",
    "sad": "难过",
    "angry": "生气",
    "fearful": "害怕",
    "disgruntled": "不满",
    "calm": "平静",
    "chat": "闲聊",
    "assistant": "助手",
    "customerservice": "客服",
    "friendly": "友好",
    "lyrical": "抒情",
    "newscast": "播音",
    "sorry": "抱歉",
    "whispering": "耳语",
}


def clean_text(value, limit=800):
    text = str(value or "").strip()
    if not text:
        raise ValueError("先写一句话")
    if len(text) > limit:
        raise ValueError(f"一次最多 {limit} 字")
    return text


def clamp_float(value, low, high, default=0.0):
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def clamp_int(value, low, high, default=0):
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def signed(value, unit):
    return f"{value:+d}{unit}"


def local_url(value, default):
    url = str(value or default).strip().rstrip("/")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("API 地址必须是 http/https")
    if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("为了安全，GPT-SoVITS API 只允许本机地址")
    return url


def build_ssml(text, voice, style, style_degree, role, rate, pitch, volume):
    body = saxutils.escape(text)
    prosody = (
        f'<prosody rate="{signed(rate, "%")}" pitch="{signed(pitch, "%")}" '
        f'volume="{signed(volume, "%")}">{body}</prosody>'
    )
    if style and style != "general":
        attrs = f' style="{saxutils.escape(style)}"'
        attrs += f' styledegree="{style_degree:.2f}"'
        if role:
            attrs += f' role="{saxutils.escape(role)}"'
        inner = f"<mstts:express-as{attrs}>{prosody}</mstts:express-as>"
    else:
        inner = prosody
    return (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        'xmlns:mstts="http://www.w3.org/2001/mstts" xml:lang="zh-CN">'
        f'<voice name="{saxutils.escape(voice)}">{inner}</voice></speak>'
    )


def request_audio(url, body, headers, timeout=90):
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(), response.headers.get("Content-Type", "")


def list_refs():
    curated = [
        ("foxy_0001.wav", "平静"),
        ("foxy_0002.wav", "平静"),
        ("foxy_0181.wav", "温柔"),
        ("foxy_0261.wav", "开心"),
        ("foxy_0262.wav", "开心"),
        ("foxy_0301.wav", "撒娇"),
        ("foxy_0302.wav", "撒娇"),
        ("foxy_0333.wav", "害羞"),
        ("foxy_0353.wav", "认真"),
        ("foxy_0381.wav", "生气"),
    ]
    items = []
    seen = set()
    for name, mood in curated:
        path = DATASET_DIR / name
        if path.exists():
            key = str(path.resolve())
            seen.add(key)
            items.append({"label": f"训练集 · {name}（{mood}）", "path": key})
    for directory, label in ((DATASET_DIR, "训练集"), (AUDITION_DIR, "试听")):
        if not directory.exists():
            continue
        for path in sorted(directory.glob("*.wav")):
            key = str(path.resolve())
            if key in seen:
                continue
            seen.add(key)
            items.append({"label": f"{label} · {path.name}", "path": key})
    return items[:16]


def gpt_status(api_url):
    try:
        url = local_url(api_url, DEFAULT_GPT_URL) + "/docs"
        request = urllib.request.Request(url, headers={"User-Agent": "FoxyVoiceStudio/1.0"})
        with urllib.request.urlopen(request, timeout=2) as response:
            return response.status < 500
    except Exception:
        return False


class Handler(BaseHTTPRequestHandler):
    server_version = "FoxyVoiceStudio/1.0"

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

    def send_audio(self, audio, mime, headers=None):
        self.send_response(200)
        self.send_header("Content-Type", mime or "audio/wav")
        self.send_header("Content-Length", str(len(audio)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(audio)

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
        if self.path == "/api/health":
            self.send_json(
                200,
                {
                    "ok": True,
                    "azureKey": bool(AZURE_KEY),
                    "region": DEFAULT_REGION,
                    "gptUrl": DEFAULT_GPT_URL,
                    "gptOnline": gpt_status(DEFAULT_GPT_URL),
                    "refs": list_refs(),
                    "voices": VOICES,
                    "styles": STYLE_LABELS,
                    "roles": ROLES,
                },
            )
            return
        if self.path.startswith("/api/gpt/status"):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            url = query.get("url", [DEFAULT_GPT_URL])[0]
            self.send_json(200, {"ok": True, "online": gpt_status(url), "url": url})
            return
        self.send_json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 50000:
                raise ValueError("请求体为空或过大")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if self.path == "/api/azure":
                self.handle_azure(payload)
                return
            if self.path == "/api/gpt":
                self.handle_gpt(payload)
                return
            self.send_json(404, {"ok": False, "error": "not found"})
        except Exception as error:
            self.send_json(500, {"ok": False, "error": str(error)})

    def handle_azure(self, payload):
        global AZURE_KEY
        key = str(payload.get("key") or "").strip() or AZURE_KEY
        if not key:
            self.send_json(400, {"ok": False, "error": "请先填写 Azure Speech Key，或设置 AZURE_SPEECH_KEY 环境变量"})
            return
        region = str(payload.get("region") or DEFAULT_REGION).strip()
        text = clean_text(payload.get("text"))
        voice = str(payload.get("voice") or "zh-CN-XiaoyiNeural")
        if voice not in VOICES:
            raise ValueError("不支持的 Azure 音色")
        style = str(payload.get("style") or "general")
        if style not in VOICES[voice]["styles"]:
            raise ValueError("该音色不支持这个 style")
        style_degree = clamp_float(payload.get("styledegree", 1.1), 0.01, 2.0, 1.1)
        role = str(payload.get("role") or "")
        if role and role not in ROLES:
            raise ValueError("不支持的 role")
        rate = clamp_int(payload.get("rate", 5), -50, 50, 5)
        pitch = clamp_int(payload.get("pitch", 10), -50, 50, 10)
        volume = clamp_int(payload.get("volume", 0), -50, 50, 0)
        ssml = build_ssml(text, voice, style, style_degree, role, rate, pitch, volume)
        endpoint = f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "riff-48khz-16bit-mono-pcm",
            "User-Agent": "FoxyVoiceStudio/1.0",
        }
        try:
            audio, mime = request_audio(endpoint, ssml.encode("utf-8"), headers)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:600]
            if error.code == 401:
                detail = "Key 无效、已过期，或 region 与资源不匹配"
            self.send_json(502, {"ok": False, "error": f"Azure {error.code}: {detail}"})
            return
        if not audio:
            self.send_json(502, {"ok": False, "error": "Azure 没有返回音频"})
            return
        AZURE_KEY = key
        self.send_audio(
            audio,
            mime or "audio/wav",
            {
                "X-Foxy-Engine": "azure",
                "X-Foxy-Voice": urllib.parse.quote(voice),
                "X-Foxy-Style": urllib.parse.quote(style),
                "X-Foxy-StyleDegree": str(style_degree),
                "X-Foxy-Rate": str(rate),
                "X-Foxy-Pitch": str(pitch),
                "X-Foxy-Volume": str(volume),
            },
        )

    def handle_gpt(self, payload):
        api_url = local_url(payload.get("apiUrl"), DEFAULT_GPT_URL)
        text = clean_text(payload.get("text"))
        ref_audio = Path(str(payload.get("refAudio") or "")).expanduser()
        if not ref_audio.exists() or ref_audio.suffix.lower() not in (".wav", ".mp3", ".flac", ".ogg", ".m4a"):
            raise ValueError("参考音频不存在，或不是支持的音频格式")
        prompt_text = str(payload.get("promptText") or "").strip()
        if not prompt_text:
            raise ValueError("参考文本不能为空")
        text_lang = str(payload.get("textLang") or "zh")
        prompt_lang = str(payload.get("promptLang") or "zh")
        split = str(payload.get("textSplitMethod") or "cut5")
        batch_size = clamp_int(payload.get("batchSize", 1), 1, 8, 1)
        temperature = clamp_float(payload.get("temperature", 1.0), 0.1, 1.5, 1.0)
        top_k = clamp_int(payload.get("topK", 15), 1, 100, 15)
        top_p = clamp_float(payload.get("topP", 1.0), 0.05, 1.0, 1.0)
        speed_factor = clamp_float(payload.get("speedFactor", 1.0), 0.7, 1.4, 1.0)
        fragment_interval = clamp_float(payload.get("fragmentInterval", 0.3), 0.05, 1.0, 0.3)
        repetition_penalty = clamp_float(payload.get("repetitionPenalty", 1.35), 1.0, 2.0, 1.35)
        body = json.dumps(
            {
                "text": text,
                "text_lang": text_lang,
                "ref_audio_path": str(ref_audio),
                "prompt_text": prompt_text,
                "prompt_lang": prompt_lang,
                "text_split_method": split,
                "batch_size": batch_size,
                "media_type": "wav",
                "streaming_mode": False,
                "temperature": temperature,
                "top_k": top_k,
                "top_p": top_p,
                "speed_factor": speed_factor,
                "fragment_interval": fragment_interval,
                "repetition_penalty": repetition_penalty,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        headers = {"Content-Type": "application/json", "User-Agent": "FoxyVoiceStudio/1.0"}
        try:
            audio, mime = request_audio(api_url + "/tts", body, headers, timeout=180)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:600]
            self.send_json(502, {"ok": False, "error": f"GPT-SoVITS {error.code}: {detail}"})
            return
        if not audio or not mime.startswith("audio/"):
            detail = audio.decode("utf-8", "replace")[:600] if audio else "空响应"
            self.send_json(502, {"ok": False, "error": f"GPT-SoVITS 返回非音频：{detail}"})
            return
        self.send_audio(
            audio,
            mime,
            {
                "X-Foxy-Engine": "gpt-sovits",
                "X-Foxy-Ref": urllib.parse.quote(ref_audio.name),
                "X-Foxy-Lang": text_lang,
            },
        )


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}"
    print(f"Foxy Voice Studio: {url}")
    print("Azure key 只保存在本进程内存，不写入文件；刷新页面需要重新填写。")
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
