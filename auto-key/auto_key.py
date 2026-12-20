#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""连按 / 按住 键盘按键的小工具（Windows，免安装任何第三方依赖）

用法示例：
    python auto_key.py 空格 100              每 100 毫秒按一次空格
    python auto_key.py f 500 --hold 150      F 键每 500 毫秒一次，每次按住 150 毫秒
    python auto_key.py w 50 --only 游戏名     只在标题含“游戏名”的窗口位于前台时才按键
    python auto_key.py space 0 --mode hold   一直按住空格不放
    python auto_key.py 1 30 --count 100      连按 1 键 100 次后自动停止

热键（全局，任何窗口下都生效）：
    F8   开始 / 暂停
    F9   退出

注意：
    * 游戏以管理员权限运行时，本脚本也要用管理员权限运行，否则按键会被 UIPI 拦掉。
    * 少数只认 Raw Input / 反作弊严格的游戏，系统级 SendInput 也会被忽略，
      这类只能用硬件方案（Arduino/KMBox 等），软件无解。
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import sys
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
ULONG_PTR = ctypes.c_size_t

VK_SHIFT = 0x10
VK_F8 = 0x77
VK_F9 = 0x78


# --------------------------------------------------------------------------- #
# Win32 结构体
# --------------------------------------------------------------------------- #
class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wt.LONG),
        ("dy", wt.LONG),
        ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", wt.WORD),
        ("wScan", wt.WORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = (
        ("uMsg", wt.DWORD),
        ("wParamL", wt.WORD),
        ("wParamH", wt.WORD),
    )


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = (("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT))

    _fields_ = (("type", wt.DWORD), ("u", _U))


user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wt.UINT
user32.MapVirtualKeyW.argtypes = (wt.UINT, wt.UINT)
user32.MapVirtualKeyW.restype = wt.UINT
user32.VkKeyScanW.argtypes = (wt.WCHAR,)
user32.VkKeyScanW.restype = ctypes.c_short
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = (wt.HWND, ctypes.POINTER(wt.DWORD))
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetKeyNameTextW.argtypes = (wt.LONG, wt.LPWSTR, ctypes.c_int)
user32.GetKeyNameTextW.restype = ctypes.c_int
kernel32.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = (wt.HANDLE,)
kernel32.CloseHandle.restype = wt.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = (
    wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL
kernel32.GetConsoleWindow.restype = wt.HWND
user32.GetWindowTextLengthW.argtypes = (wt.HWND,)
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int
kernel32.SetConsoleTitleW.argtypes = (wt.LPCWSTR,)
kernel32.SetConsoleTitleW.restype = wt.BOOL
kernel32.GetStdHandle.argtypes = (wt.DWORD,)
kernel32.GetStdHandle.restype = wt.HANDLE
kernel32.GetConsoleMode.argtypes = (wt.HANDLE, ctypes.POINTER(wt.DWORD))
kernel32.GetConsoleMode.restype = wt.BOOL
kernel32.SetConsoleMode.argtypes = (wt.HANDLE, wt.DWORD)
kernel32.SetConsoleMode.restype = wt.BOOL


# --------------------------------------------------------------------------- #
# 键名 → 虚拟键码
# --------------------------------------------------------------------------- #
VK_NAMES = {
    "space": 0x20, "空格": 0x20,
    "enter": 0x0D, "return": 0x0D, "回车": 0x0D,
    "tab": 0x09, "制表": 0x09,
    "esc": 0x1B, "escape": 0x1B, "退出键": 0x1B,
    "backspace": 0x08, "退格": 0x08,
    "delete": 0x2E, "del": 0x2E, "删除": 0x2E,
    "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "上": 0x26, "下": 0x28, "左": 0x25, "右": 0x27,
    "shift": 0x10, "ctrl": 0x11, "control": 0x11, "alt": 0x12,
    "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C,
    "capslock": 0x14, "大小写": 0x14,
    "numlock": 0x90, "scrolllock": 0x91,
    "pause": 0x13, "printscreen": 0x2C,
    "minus": 0xBD, "plus": 0xBB, "equal": 0xBB,
    "comma": 0xBC, "period": 0xBE, "slash": 0xBF,
    "semicolon": 0xBA, "quote": 0xDE,
    "backslash": 0xDC, "`": 0xC0,
}
for _i in range(1, 13):
    VK_NAMES[f"f{_i}"] = 0x6F + _i

# 需要带上“扩展键”标记的键，否则某些游戏识别不出来
EXTENDED_VKS = {
    0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,  # PgUp/PgDn/End/Home/方向键
    0x2D, 0x2E, 0x2C, 0x90, 0x6F,                    # Ins/Del/PrtSc/NumLock/小键盘除号
}


def resolve_key(spec: str) -> tuple[int, int]:
    """把用户写的键名解析成 (虚拟键码, 是否需要按住 Shift)。"""
    s = spec.strip()
    if not s:
        raise ValueError("键名不能为空")
    low = s.lower()
    if low in VK_NAMES:
        return VK_NAMES[low], 0
    if len(s) == 1:
        # 单个英文字母一律按“不按 Shift”的那颗键发出去：
        # 游戏里绑定的是物理键，多按一个 Shift 反而会被当成组合键
        if s.isascii() and s.isalpha():
            return ord(s.upper()), 0
        r = user32.VkKeyScanW(s)
        if r == -1:
            raise ValueError(f"无法识别这个字符：{s!r}")
        return r & 0xFF, (1 if (r >> 8) & 0x01 else 0)
    raise ValueError(f"无法识别这个键名：{s!r}（单个字符或 space/enter/f1/up 这类名字）")


# --------------------------------------------------------------------------- #
# 发送按键
# --------------------------------------------------------------------------- #
def _send(vk: int, scan: int, keyup: bool, extended: bool | None = None) -> None:
    flags = KEYEVENTF_KEYUP if keyup else 0
    wvk = vk
    if scan:
        flags |= KEYEVENTF_SCANCODE
        wvk = 0
        if extended is None:
            extended = vk in EXTENDED_VKS
        if extended:
            flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT(type=INPUT_KEYBOARD,
                u=INPUT._U(ki=KEYBDINPUT(wvk, scan, flags, 0, 0)))
    if user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) != 1:
        raise ctypes.WinError(ctypes.get_last_error())


class KeyPuncher:
    """按一个键的封装：支持“连按”和“一直按住”两种模式。

    binding 是“直接按住键盘上那颗键”采到的 (虚拟键码, 扫描码, 是否扩展键)，
    给了 binding 就不用再按名字解析——这样发出去的一定是你按的那颗键。
    """

    def __init__(self, spec: str | None = None, hold_seconds: float = 0.04,
                 binding: tuple[int, int, bool] | None = None):
        if binding is not None:
            self.vk, self.scan, self.extended = binding
            self.need_shift = 0
        else:
            if not spec:
                raise ValueError("键名不能为空")
            self.vk, self.need_shift = resolve_key(spec)
            self.scan = user32.MapVirtualKeyW(self.vk, 0)   # 0 = 转成扫描码
            self.extended = None                            # 按 vk 自动判断
        self.shift_scan = user32.MapVirtualKeyW(VK_SHIFT, 0)
        self.hold = hold_seconds
        self.is_down = False

    def down(self) -> None:
        if self.is_down:
            return
        if self.need_shift:
            _send(VK_SHIFT, self.shift_scan, False)
        _send(self.vk, self.scan, False, self.extended)
        self.is_down = True

    def up(self) -> None:
        if not self.is_down:
            return
        _send(self.vk, self.scan, True, self.extended)
        if self.need_shift:
            _send(VK_SHIFT, self.shift_scan, True)
        self.is_down = False

    def tap(self) -> None:
        """按一下再松开（按下保持 hold 秒）。"""
        if self.need_shift:
            _send(VK_SHIFT, self.shift_scan, False)
        _send(self.vk, self.scan, False, self.extended)
        time.sleep(self.hold)
        _send(self.vk, self.scan, True, self.extended)
        if self.need_shift:
            _send(VK_SHIFT, self.shift_scan, True)


MOUSE_VKS = {0x01, 0x02, 0x04, 0x05, 0x06}   # 鼠标左/右/中/侧键，绑定按键时要跳过

# 常用键的中文名字（系统的 GetKeyNameText 有些机器会返回英文，中文更好认）
CN_KEY_NAMES = {
    0x08: "退格", 0x09: "Tab", 0x0D: "回车", 0x13: "Pause", 0x14: "CapsLock",
    0x1B: "Esc", 0x20: "空格", 0x21: "PageUp", 0x22: "PageDown",
    0x23: "End", 0x24: "Home", 0x25: "左方向键", 0x26: "上方向键",
    0x27: "右方向键", 0x28: "下方向键", 0x2C: "PrintScreen", 0x2D: "Insert",
    0x2E: "Delete", 0x5B: "Win", 0x5C: "Win", 0x90: "NumLock", 0x91: "ScrollLock",
    0x10: "Shift", 0x11: "Ctrl", 0x12: "Alt",
    0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/",
    0xC0: "`", 0xDB: "[", 0xDC: "\\", 0xDD: "]", 0xDE: "'",
    0x60: "小键盘0", 0x61: "小键盘1", 0x62: "小键盘2", 0x63: "小键盘3",
    0x64: "小键盘4", 0x65: "小键盘5", 0x66: "小键盘6", 0x67: "小键盘7",
    0x68: "小键盘8", 0x69: "小键盘9", 0x6A: "小键盘*", 0x6B: "小键盘+",
    0x6D: "小键盘-", 0x6E: "小键盘.", 0x6F: "小键盘/",
}
for _n in range(1, 13):
    CN_KEY_NAMES[0x6F + _n] = f"F{_n}"
del _n


def key_name(vk: int, scan: int, extended: bool) -> str:
    """键名：先查自己的中文表，再问系统（跟着系统语言走），最后退化成码。"""
    if vk in CN_KEY_NAMES:
        return CN_KEY_NAMES[vk]
    if 0x41 <= vk <= 0x5A:                 # 字母键
        return chr(vk)
    if 0x30 <= vk <= 0x39:                 # 数字键
        return chr(vk)
    if scan:
        lparam = (scan << 16) | (0x01000000 if extended else 0)
        buf = ctypes.create_unicode_buffer(64)
        n = user32.GetKeyNameTextW(lparam, buf, 64)
        if n > 0 and buf.value:
            return buf.value
    return f"VK 0x{vk:02X}"


def key_binding(vk: int) -> tuple[int, int, bool]:
    """虚拟键码 → (vk, 扫描码, 是否扩展键)。"""
    scan = int(user32.MapVirtualKeyW(vk, 0))
    extended = vk in EXTENDED_VKS
    return vk, scan, extended


class KeyCapture:
    """“按下键盘上的那颗键”——不依赖焦点，全局轮询，取第一颗新按下的键。"""

    MAX_VK = 0xFF

    def __init__(self, ignore: set[int] | None = None):
        self.ignore = set(MOUSE_VKS) | set(ignore or ())
        self._prev = {vk: bool(user32.GetAsyncKeyState(vk) & 0x8000)
                      for vk in range(1, self.MAX_VK + 1)}

    def poll(self) -> tuple[int, int, bool, str] | None:
        for vk in range(1, self.MAX_VK + 1):
            down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
            was = self._prev[vk]
            self._prev[vk] = down
            if down and not was and vk not in self.ignore:
                scan, extended = key_binding(vk)[1:]
                return vk, scan, extended, key_name(vk, scan, extended)
        return None


# --------------------------------------------------------------------------- #
# 杂项
# --------------------------------------------------------------------------- #
def foreground_title() -> str:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def foreground_pid() -> int:
    """当前前台窗口属于哪个进程（0 = 没有前台窗口）。"""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def process_exe(pid: int) -> str:
    """进程的 exe 全路径；打不开就是空串（多半是权限不够，比如对面是管理员进程）。"""
    if not pid:
        return ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(h)


def process_accessible(pid: int) -> bool:
    """能不能打开这个进程（能打开基本说明权限够，发键不会被 UIPI 拦）。"""
    return bool(process_exe(pid))


def is_elevated() -> bool:
    """本程序是不是以管理员身份运行。"""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def disable_quick_edit() -> None:
    """关掉控制台的“快速编辑”，否则误点一下窗口程序就卡住不动了。"""
    STD_INPUT = -10
    ENABLE_QUICK_EDIT = 0x0040
    ENABLE_EXTENDED_FLAGS = 0x0080
    h = kernel32.GetStdHandle(STD_INPUT)
    if not h:
        return
    mode = wt.DWORD()
    if not kernel32.GetConsoleMode(h, ctypes.byref(mode)):
        return
    new_mode = (mode.value | ENABLE_EXTENDED_FLAGS) & ~ENABLE_QUICK_EDIT
    kernel32.SetConsoleMode(h, new_mode)


def set_title(text: str) -> None:
    try:
        kernel32.SetConsoleTitleW(text)
    except Exception:
        pass


class Hotkeys:
    """用 GetAsyncKeyState 轮询热键，只认“刚按下”的那一瞬间。"""

    def __init__(self, keys: list[int]):
        # 初始当作“已经按下”，这样启动前就按住的键不会触发一次假动作
        self._prev = {k: True for k in keys}

    def pressed(self, vk: int) -> bool:
        down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
        was = self._prev.get(vk, False)
        self._prev[vk] = down
        return down and not was


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="auto_key.py",
        description="连按 / 按住 键盘上的某一个键（Windows，免安装）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="热键：F8 开始/暂停，F9 退出",
    )
    p.add_argument("key", nargs="?", help="要按的键：单个字符（a、1、;）或名字（space/enter/f1/up…）")
    p.add_argument("interval", nargs="?", type=float, help="两次按键的间隔，毫秒（默认 100）")
    p.add_argument("--hold", type=float, default=None,
                   help="每次按下保持多少毫秒（默认 40；游戏里按键没反应就调大）")
    p.add_argument("--count", type=int, default=0, help="按多少次后自动停（默认 0 = 无限）")
    p.add_argument("--mode", choices=("tap", "hold"), default="tap",
                   help="tap = 反复按（默认）；hold = 一直按住不放")
    p.add_argument("--only", default="",
                   help="只有标题包含这段文字的窗口在前台时才按键（建议游戏里一定加上）")
    p.add_argument("--start-delay", type=float, default=3.0,
                   help="启动后等几秒再开始（默认 3 秒，方便切回游戏）")
    p.add_argument("--paused", action="store_true", help="启动后先暂停，按 F8 才开始")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    # 没给参数时（比如双击 bat）用问答方式补齐
    if args.key is None:
        if sys.stdin is not None and sys.stdin.isatty():
            try:
                args.key = input("要按的键（直接回车 = 空格 space）: ").strip() or "space"
                raw = input("间隔毫秒（直接回车 = 100）: ").strip()
                args.interval = float(raw) if raw else 100.0
            except (EOFError, ValueError):
                args.key = args.key or "space"
                args.interval = args.interval or 100.0
        else:
            args.key = "space"
    if args.interval is None:
        args.interval = 100.0

    if args.interval < 0:
        print("间隔不能是负数")
        return 2
    if args.count < 0:
        print("次数不能是负数")
        return 2

    try:
        hold_ms = args.hold if args.hold is not None else 40.0
        puncher = KeyPuncher(args.key, max(0.001, hold_ms / 1000.0))
    except ValueError as e:
        print(f"错误：{e}")
        return 2

    interval = args.interval / 1000.0

    disable_quick_edit()
    console_hwnd = int(kernel32.GetConsoleWindow() or 0)

    print("=" * 46)
    print(f"  按键：{args.key}    间隔：{args.interval:g} 毫秒    模式：{'一直按住' if args.mode == 'hold' else '反复按'}")
    if args.count:
        print(f"  次数：{args.count} 次后自动停止")
    if args.only:
        print(f"  仅在标题含「{args.only}」的窗口在前台时按键")
    print("  F8 = 开始 / 暂停        F9 = 退出")
    print("=" * 46)

    hk = Hotkeys([VK_F8, VK_F9])
    running = not args.paused
    presses = 0
    held = False
    last_title = 0.0

    def refresh_title(state: str) -> None:
        nonlocal last_title
        now = time.perf_counter()
        if now - last_title < 0.4:
            return
        last_title = now
        set_title(f"连按 {args.key} | {state} | 已按 {presses} 次")

    def release_if_held() -> None:
        nonlocal held
        if held:
            try:
                puncher.up()
            except OSError:
                pass
            held = False

    try:
        if running and args.start_delay > 0:
            for left in range(int(args.start_delay), 0, -1):
                set_title(f"连按 {args.key} | {left} 秒后开始…")
                print(f"  {left} 秒后开始，请切回游戏窗口…")
                time.sleep(1)
            print("  开始（F8 暂停 / F9 退出）")

        set_title(f"连按 {args.key} | 运行中 | 已按 0 次")
        next_press = time.perf_counter()

        while True:
            if hk.pressed(VK_F9):
                print("\n  收到 F9，退出。")
                break
            if hk.pressed(VK_F8):
                running = not running
                if not running:
                    release_if_held()
                    print("  已暂停（F8 继续 / F9 退出）")
                    refresh_title("已暂停")
                else:
                    next_press = time.perf_counter()
                    print("  继续")

            if not running:
                time.sleep(0.02)
                continue

            # 窗口检查：停在自己的控制台、或前台不是指定窗口时，一个键都不发
            if console_hwnd and int(user32.GetForegroundWindow() or 0) == console_hwnd:
                release_if_held()
                refresh_title("等待（切回游戏窗口）")
                time.sleep(0.15)
                next_press = time.perf_counter()
                continue
            if args.only and args.only.lower() not in foreground_title().lower():
                release_if_held()
                refresh_title("等待（切回游戏窗口）")
                time.sleep(0.15)
                next_press = time.perf_counter()
                continue

            if args.count and presses >= args.count:
                print(f"\n  已达到 {args.count} 次，自动停止。")
                break

            if args.mode == "hold":
                if not held:
                    puncher.down()
                    held = True
                refresh_title("按住中")
                time.sleep(0.05)
                continue

            now = time.perf_counter()
            if now < next_press:
                time.sleep(min(0.008, next_press - now))
                continue
            puncher.tap()
            presses += 1
            refresh_title("运行中")
            next_press += interval
            if next_press < time.perf_counter():          # 卡顿过后不要爆按
                next_press = time.perf_counter() + interval
    except KeyboardInterrupt:
        print("\n  收到 Ctrl+C，退出。")
    finally:
        release_if_held()
        set_title(f"连按 {args.key} | 已停止 | 共按 {presses} 次")
        print(f"  结束，共按 {presses} 次。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
