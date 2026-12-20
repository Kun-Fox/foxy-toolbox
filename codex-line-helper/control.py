"""Windows 双击入口。保持控制台可见，并确认后台程序的状态。"""
import json
from pathlib import Path
import subprocess
import sys
import time

import watch


def has_listener():
    """只查询当前 Windows 会话中是否有同名监听程序。"""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenMutexW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.OpenMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenMutexW(0x00100000, False, watch.MUTEX_NAME)
    if not handle:
        return ctypes.get_last_error() == 5
    kernel.CloseHandle(handle)
    return True


def active():
    try:
        state = json.loads(watch.STATUS.read_text(encoding="utf-8"))
        if state["state"] != "running":
            return None
        pid = int(state["pid"])
        if pid <= 0:
            return None
        # 通过系统进程句柄判断存活，不向目标进程发送信号。
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x00100000, False, pid)
        if not handle:
            return None
        try:
            if kernel.WaitForSingleObject(handle, 0) != 258:
                return None
        finally:
            kernel.CloseHandle(handle)
        age = time.time() - watch.dt.datetime.fromisoformat(state["time"]).timestamp()
        return state if -5 <= age <= 75 else None
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def show(state):
    if state:
        print("后台监听中    PID", state["pid"], "   上次心跳", state["time"][11:19])
        print("关闭本窗口后仍会监听。需要结束时请双击「停止.cmd」。")
    else:
        print("当前目录没有活动心跳。")
    try:
        node = watch.resolve_profile()[0]
        print("v2rayN 当前线路：", "AWS 日本 %s 号" % node if node else "不在指定的 4 条线路内，暂不切换")
    except (OSError, ValueError, KeyError, TypeError, watch.sqlite3.Error):
        print("未能确认线路。请检查 FOXY_V2RAYN_DIR 和 4 个节点的名称。")
    try:
        watch.latest_file()
        print("Codex 日志文件已找到。")
    except (OSError, ValueError):
        print("未找到日志，请检查 CODEX_HOME 或启动 Codex。")
    print("工具目录：", watch.ROOT)


def main(action):
    state = active()
    if not state and has_listener():
        print("检测到已有监听，但本目录没有有效心跳。")
        print("若已在其他目录启动，请到原目录查看状态或停止。")
        print("若刚启动或刚停止，请稍后再试。")
        if action == "status":
            show(None)
        return 1 if action == "stop" else 0
    if action == "status":
        show(state)
        return 0
    if action == "start":
        if state:
            print("已经启动，保留原有进程。")
            show(state)
            return 0
        if not (watch.ROOT / "switch.ps1").is_file():
            print("缺少 switch.ps1。请完整解压工具包。")
            return 1
        print("正在启动线路助手…", flush=True)
        exe = Path(sys.executable).with_name("pythonw.exe")
        child = subprocess.Popen(
            [str(exe if exe.exists() else sys.executable), "-B", "-X", "utf8", str(watch.ROOT / "watch.py")],
            cwd=watch.ROOT, creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            state = active()
            if state:
                print("启动成功。" if state["pid"] == child.pid else "已有监听进程。")
                show(state)
                return 0
            if child.poll() is not None:
                break
            time.sleep(0.15)
        print("未确认启动。请检查其他目录是否已经启动助手、目录是否可写，以及线路记录.log。")
        return 1
    if action == "stop":
        if not state:
            print("当前目录没有活动心跳，无需重复停止。")
            return 0
        print("正在等待监听结束，当前线路保持不变…", flush=True)
        watch.STOP.touch()
        for _ in range(160):
            time.sleep(0.2)
            if not active() and not watch.STOP.exists():
                print("已停止监听。")
                return 0
        print("停止请求已发出，尚未确认退出，请稍后查看状态。")
        return 1
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1]))
    except OSError as exc:
        print("操作失败，请检查目录权限和 Python 安装。", exc)
        sys.exit(1)
