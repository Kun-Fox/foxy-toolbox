"""Codex 线路助手。在本机识别模型请求重试，按需操作 v2rayN 的配置列表。"""
import argparse
import ctypes
import datetime as dt
from collections import deque
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from contextlib import closing

ROOT = Path(__file__).resolve().parent
def app_directory():
    configured = os.environ.get("FOXY_V2RAYN_DIR")
    if configured:
        return Path(configured)
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    cmd = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Process -Name v2rayN -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Path -Unique"
    try:
        result = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", cmd],
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=5, capture_output=True)
    except subprocess.SubprocessError as exc:
        raise OSError("v2rayN discovery failed") from exc
    paths = result.stdout.decode("utf-8-sig").strip().splitlines()
    if len(paths) != 1 or not Path(paths[0]).is_file():
        raise OSError("v2rayN directory unavailable")
    return Path(paths[0]).parent


LOGDIR = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
MUTEX_NAME = "Local\\CodexFoxyLineHelper"
STOP = ROOT / "stop.signal"
STATUS = ROOT / "status.json"
NAME = re.compile(r"(?:🇯🇵\s*)?AWS日本([1-4])号\Z")
RETRY = re.compile(r'retrying response stream turn_id=([\w-]+) request=Sampling retries=(\d+) max_retries=\d+ .*?error_kind="(stream|request_timeout|connect|network)"')
BEIJING = dt.timezone(dt.timedelta(hours=8))
log = logging.getLogger("watch")
log.setLevel(logging.INFO)


def setup_log():
    target = RotatingFileHandler(ROOT / "线路记录.log", maxBytes=196608, backupCount=2, encoding="utf-8")
    target.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(target)
    if sys.stdout:
        log.addHandler(logging.StreamHandler(sys.stdout))


def readonly(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", timeout=1, uri=True))


def resolve_profile():
    cfg = app_directory() / "guiConfigs"
    current = str(json.loads((cfg / "guiNConfig.json").read_text(encoding="utf-8-sig"))["IndexId"])
    with readonly(cfg / "guiNDB.db") as db:
        profiles = {}
        for key, remarks in db.execute("select IndexId,Remarks from ProfileItem where Remarks like '%AWS%'"):
            m = NAME.fullmatch((remarks or "").strip())
            if m:
                index = int(m[1])
                if index in profiles:
                    raise ValueError("duplicate")
                profiles[index] = str(key)
    if len(profiles) != 4:
        raise ValueError("missing")
    number = next((i for i, k in profiles.items() if current == k), None)
    return number, current, profiles


def latest_file():
    candidates = [f for f in LOGDIR.glob("logs_*.sqlite") if re.fullmatch(r"logs_\d+\.sqlite", f.name)]
    return max(candidates, key=lambda f: int(f.stem[5:]))


def events(path, last_id, now):
    with readonly(path) as db:
        end = db.execute("SELECT coalesce(max(id),0) FROM logs").fetchone()[0]
        if last_id is None or last_id > end:
            return end, []
        if last_id == end:
            return end, []
        rows = db.execute("""SELECT id,ts,substr(feedback_log_body,-460) FROM logs
             WHERE id>? AND id<=? AND ts>=? AND level='WARN' AND target='codex_core::responses_retry'
             ORDER BY id""", (last_id, end, int(now) - 50))
        return end, list(rows)


class Gate:
    def __init__(self):
        self.rounds = {}
        self.recent = deque()
        self.last_attempt = -1000.0

    def check(self, row, now):
        _, stamp, message = row
        if not 0 <= now - stamp <= 45:
            return False
        match = RETRY.search(message or "")
        if not match:
            return False
        turn, count, _ = match.groups()
        count = int(count)
        self.rounds = {k: v for k, v in self.rounds.items() if stamp - v[1] < 70}
        before = self.rounds.get(turn)
        self.rounds[turn] = (count, stamp)
        while self.recent and now - self.recent[0] >= 600:
            self.recent.popleft()
        if not before or count < 2 or before[0] + 1 != count or stamp - before[1] > 55:
            return False
        if now - self.last_attempt < 80 or len(self.recent) >= 4:
            return False
        self.last_attempt = now
        return True


def operate(target, expected, apply=False):
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    args = [str(exe), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
            "-File", str(ROOT / "switch.ps1"), "-Target", str(target),
            "-AppDirectory", str(app_directory()), "-Expected", expected]
    if apply:
        args.append("-Apply")
    result = subprocess.run(args, capture_output=True, timeout=25,
                            creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    if result.returncode:
        matches = re.findall(rb'\b(?:app_unavailable|profile_changed|filter_busy|list_unavailable|keyboard_busy|key_unavailable|focus_unavailable|window_unavailable|selection_changed|target_not_unique|focus_mismatch)\b', result.stderr)
        return matches[0].decode() if matches else "switch_failed"
    if apply:
        for _ in range(12):
            if resolve_profile()[0] == target:
                return "confirmed"
            time.sleep(0.5)
        return "unconfirmed"
    return "validated" if b"validated" in result.stdout else "not_validated"


def status(state, until):
    temp = STATUS.with_suffix(".tmp")
    temp.write_text(json.dumps({"state": state, "pid": os.getpid(), "until": until,
        "time": dt.datetime.now(BEIJING).isoformat(timespec="seconds")}, ensure_ascii=False), encoding="utf-8")
    temp.replace(STATUS)


def run(until):
    end = dt.datetime.fromisoformat(until).replace(tzinfo=BEIJING).timestamp() if until else float("inf")
    STOP.unlink(missing_ok=True)
    gate = Gate()
    last, current_file, previous_error, heartbeat = None, None, "", 0
    log.info("开始监听本机 Codex 模型请求的连续网络重试。")
    try:
        while time.time() < end and not STOP.exists():
            now = time.time()
            try:
                if now - heartbeat > 25:
                    status("running", until)
                    heartbeat = now
                path = latest_file()
                if path != current_file:
                    last, current_file = None, path
                last, rows = events(path, last, now)
                for row in rows:
                    if not gate.check(row, now) or now + 35 >= end or STOP.exists():
                        continue
                    number, key, _ = resolve_profile()
                    if number is None:
                        log.info("当前节点在指定四条线路以外，保持不变。")
                        continue
                    target = number % 4 + 1
                    log.info("检测到连续重试，尝试 AWS 日本 %d → %d。", number, target)
                    gate.recent.append(now)
                    reason = operate(target, key, True)
                    if reason == "confirmed":
                        log.info("已核对 v2rayN，当前为 AWS 日本 %d 号。", target)
                    else:
                        log.warning("切换未确认，保持冷却。状态 %s", reason)
                previous_error = ""
            except (OSError, sqlite3.Error, ValueError, KeyError, subprocess.SubprocessError) as e:
                name = type(e).__name__
                if name != previous_error:
                    log.warning("暂时无法读取状态或切换，稍后重试。类别 %s", name)
                previous_error = name
            time.sleep(min(2, max(0, end - time.time())))
    finally:
        status("stopped", until)
        STOP.unlink(missing_ok=True)
        log.info("监听结束，保持当前线路。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", help="北京时间 YYYY-MM-DDTHH:MM")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--stop", action="store_true")
    ap.add_argument("--status", action="store_true")
    opts = ap.parse_args()
    if opts.status:
        try:
            record = json.loads(STATUS.read_text(encoding="utf-8"))
            heartbeat = dt.datetime.fromisoformat(record["time"]).timestamp()
            active = record["state"] == "running" and 0 <= time.time() - heartbeat <= 75
            print("监听中" if active else "已停止或心跳已过期", "上次心跳", record["time"])
        except (OSError, ValueError, KeyError, TypeError):
            print("尚无有效运行记录")
        return 0
    if opts.stop:
        STOP.touch()
        return 0
    if opts.test:
        num, key, _ = resolve_profile()
        assert num is not None
        print("active AWS", num, "app check", operate(num % 4 + 1, key))
        path = latest_file()
        last, rows = events(path, None, time.time())
        assert last and not rows
        return 0
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel.CreateMutexW(None, True, MUTEX_NAME)
    if not mutex or ctypes.get_last_error() == 183:
        return 1
    setup_log()
    run(opts.until)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
