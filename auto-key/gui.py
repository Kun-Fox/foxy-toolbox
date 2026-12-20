# -*- coding: utf-8 -*-
"""连按键盘 —— 图形界面版（给别人用的那种）

按键是「按一下就绑定」的：点“绑定按键”，然后按键盘上你要连按的那颗键，
程序记的是这颗键的虚拟键码 + 扫描码，不再靠手打键名。

每次运行都会写日志：界面上能看，同时也存到
    %LOCALAPPDATA%\\连按键盘\\log.txt
别人那边“按了没反应”的时候，把日志发过来就能查。

打包后是 连按键盘.exe，双击就能用。源码直接运行：python gui.py
"""

import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk
import traceback
from tkinter import messagebox, ttk

import auto_key as ak

APP_NAME = "连按键盘"
VERSION = "1.3"
COUNTDOWN = 3.0
LOG_KEEP_LINES = 600          # 界面日志最多留这么多行
CAPTURE_TIMEOUT = 15.0        # 等按键最多等这么久

_MUTEX = None


def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def log_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_NAME)
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        return base
    return d


def log_path() -> str:
    return os.path.join(log_dir(), "log.txt")


def already_running() -> bool:
    """同一个人点两下只留一个窗口，否则会变成两个程序一起狂按。"""
    global _MUTEX
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
    _MUTEX = k32.CreateMutexW(None, False, "AutoKeyBoard_SingleInstance_v1")
    return bool(_MUTEX) and ctypes.get_last_error() == 183   # ERROR_ALREADY_EXISTS


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.state = "idle"          # idle / countdown / running / paused
        self.cfg = None
        self.puncher = None
        self.binding = None          # (vk, scan, extended, name)
        self.presses = 0
        self.countdown_end = 0.0
        self.quit = False
        self.error = None
        self.want_start = False      # 后台线程想开始：只置标志，由界面线程去执行
        self.want_restore = False
        self.allow_self = False      # 仅测试用：允许往自己进程的窗口发键
        self.capture = None          # 正在等用户按下的那颗键
        self.capture_q = queue.Queue()
        self.capture_end = 0.0
        self.logq = queue.Queue()    # 后台线程的日志先进队列，界面线程再显示
        self._log_file = None
        self._note_reason = None
        self._note_at = 0.0

        self._open_log()
        self._build_ui()
        self._startup_report()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.worker = threading.Thread(target=self._worker, daemon=True)
        self.worker.start()
        self.root.after(100, self._tick)

    # ------------------------------------------------------------------ 日志
    def _open_log(self) -> None:
        path = log_path()
        try:                                  # 太胖就换一个，别让它无限长
            if os.path.exists(path) and os.path.getsize(path) > 2 * 1024 * 1024:
                old = os.path.join(log_dir(), "log.old.txt")
                if os.path.exists(old):
                    os.remove(old)
                os.replace(path, old)
        except Exception:
            pass
        try:
            self._log_file = open(path, "a", encoding="utf-8", errors="replace")
        except Exception:
            self._log_file = None

    def _write_file(self, line: str) -> None:
        if self._log_file is None:
            return
        try:
            self._log_file.write(line)
            self._log_file.flush()
        except Exception:
            pass

    def log(self, level: str, msg: str) -> None:
        """界面线程里直接调。"""
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {level:<5} {msg}\n"
        txt = getattr(self, "txt_log", None)
        if txt is not None:
            try:
                txt.configure(state="normal")
                txt.insert("end", line, level)
                txt.see("end")
                if int(txt.index("end-1c").split(".")[0]) > LOG_KEEP_LINES:
                    txt.delete("1.0", f"{LOG_KEEP_LINES // 2}.0")
                txt.configure(state="disabled")
            except Exception:
                pass
        self._write_file(line)

    def queue_log(self, level: str, msg: str) -> None:
        """后台线程用这个，别在线程里碰 tkinter。"""
        self.logq.put((level, msg))

    def clear_log(self) -> None:
        try:
            self.txt_log.configure(state="normal")
            self.txt_log.delete("1.0", "end")
            self.txt_log.configure(state="disabled")
        except Exception:
            pass
        self.log("INFO", "日志已清空（文件里的记录不会被删）")

    def open_log_folder(self) -> None:
        try:
            os.startfile(log_dir())
        except Exception as e:
            messagebox.showwarning(APP_NAME, f"打不开日志文件夹：{e}", parent=self.root)

    def _startup_report(self) -> None:
        try:
            dpi = self.root.winfo_fpixels("1i")
        except Exception:
            dpi = 0
        self.log("INFO", f"--- {APP_NAME} v{VERSION} 启动 {time.strftime('%Y-%m-%d %H:%M:%S')} ---")
        self.log("INFO", f"程序：{sys.executable}")
        self.log("INFO", f"打包运行：{hasattr(sys, '_MEIPASS')} ｜ Python {sys.version.split()[0]} ｜ 屏幕 DPI {dpi:.0f}")
        self.log("INFO", f"权限：{'管理员' if ak.is_elevated() else '普通用户'}")
        self.log("INFO", f"系统：{sys.getwindowsversion().major}.{sys.getwindowsversion().minor} build {sys.getwindowsversion().build}")
        self.log("INFO", f"日志文件：{log_path()}")

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        root = self.root
        root.title(f"{APP_NAME} v{VERSION}")
        try:
            ico = resource_path("key.ico")
            if os.path.exists(ico):
                root.iconbitmap(default=ico)
        except Exception:
            pass

        base_font = ("Microsoft YaHei UI", 10)
        small_font = ("Microsoft YaHei UI", 9)
        style = ttk.Style(root)
        style.configure("TLabel", font=base_font)
        style.configure("TButton", font=base_font)
        style.configure("Big.TButton", font=("Microsoft YaHei UI", 12, "bold"), padding=(26, 9))
        style.configure("Status.TLabel", font=("Microsoft YaHei UI", 11, "bold"), foreground="#1a5fb4")
        style.configure("Hint.TLabel", foreground="#707070", font=small_font)

        frm = ttk.Frame(root, padding=(18, 14, 18, 12))
        frm.grid(row=0, column=0, sticky="nsew")
        frm.columnconfigure(1, weight=1)

        row = 0
        ttk.Label(frm, text="要按的键").grid(row=row, column=0, sticky="w", pady=5, padx=(0, 10))
        keyrow = ttk.Frame(frm)
        keyrow.grid(row=row, column=1, sticky="we", pady=5)
        keyrow.columnconfigure(0, weight=1)
        self.var_key = tk.StringVar(value="（还没绑定）")
        self.lbl_key = ttk.Label(keyrow, textvariable=self.var_key, style="Status.TLabel", width=16)
        self.lbl_key.grid(row=0, column=0, sticky="w")
        self.btn_bind = ttk.Button(keyrow, text="绑定按键…", command=self.on_bind_click, width=12)
        self.btn_bind.grid(row=0, column=1, sticky="e", padx=(8, 0))

        row += 1
        ttk.Label(frm, text="", style="Hint.TLabel").grid(row=row, column=0)
        ttk.Label(frm, text="点“绑定按键…”，然后按下键盘上你要连按的那颗键（不用手打键名）",
                  style="Hint.TLabel").grid(row=row, column=1, sticky="w")

        row += 1
        ttk.Label(frm, text="间隔（毫秒）").grid(row=row, column=0, sticky="w", pady=5, padx=(0, 10))
        self.var_interval = tk.StringVar(value="100")
        ttk.Spinbox(frm, from_=10, to=60000, increment=10, textvariable=self.var_interval,
                    width=8, font=base_font).grid(row=row, column=1, sticky="w", pady=5)

        row += 1
        ttk.Label(frm, text="每次按住（毫秒）").grid(row=row, column=0, sticky="w", pady=5, padx=(0, 10))
        self.var_hold = tk.StringVar(value="40")
        ttk.Spinbox(frm, from_=5, to=5000, increment=5, textvariable=self.var_hold,
                    width=8, font=base_font).grid(row=row, column=1, sticky="w", pady=5)

        row += 1
        ttk.Label(frm, text="方式").grid(row=row, column=0, sticky="w", pady=5, padx=(0, 10))
        self.var_mode = tk.StringVar(value="tap")
        box = ttk.Frame(frm)
        box.grid(row=row, column=1, sticky="w", pady=5)
        ttk.Radiobutton(box, text="一直重复按", value="tap", variable=self.var_mode).pack(side="left")
        ttk.Radiobutton(box, text="按住不放", value="hold", variable=self.var_mode).pack(side="left", padx=(16, 0))

        row += 1
        ttk.Label(frm, text="最多按几次").grid(row=row, column=0, sticky="w", pady=5, padx=(0, 10))
        self.var_count = tk.StringVar(value="0")
        cnt = ttk.Frame(frm)
        cnt.grid(row=row, column=1, sticky="w", pady=5)
        ttk.Spinbox(cnt, from_=0, to=999999, increment=10, textvariable=self.var_count,
                    width=8, font=base_font).pack(side="left")
        ttk.Label(cnt, text="（0 = 一直按）", style="Hint.TLabel").pack(side="left", padx=(8, 0))

        row += 1
        ttk.Separator(frm, orient="horizontal").grid(row=row, column=0, columnspan=2, sticky="ew", pady=10)

        row += 1
        ttk.Label(frm, text="只在窗口标题包含").grid(row=row, column=0, sticky="w", pady=5, padx=(0, 10))
        onlyrow = ttk.Frame(frm)
        onlyrow.grid(row=row, column=1, sticky="we", pady=5)
        onlyrow.columnconfigure(0, weight=1)
        self.var_only = tk.StringVar(value="")
        ttk.Entry(onlyrow, textvariable=self.var_only, font=base_font).grid(row=0, column=0, sticky="we")
        ttk.Button(onlyrow, text="填入当前窗口", width=13,
                   command=self.on_fill_title).grid(row=0, column=1, padx=(8, 0))

        row += 1
        ttk.Label(frm, text="（可留空；填了以后，切到别的窗口会自动停手）", style="Hint.TLabel").grid(
            row=row, column=0, columnspan=2, sticky="w")

        row += 1
        self.var_minimize = tk.BooleanVar(value=True)
        ttk.Checkbutton(frm, text="点开始后自动最小化到任务栏", variable=self.var_minimize).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(10, 0))

        row += 1
        btns = ttk.Frame(frm)
        btns.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(14, 6))
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)
        self.btn_start = ttk.Button(btns, text="开始 (F8)", style="Big.TButton", command=self.on_start_click)
        self.btn_start.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.btn_stop = ttk.Button(btns, text="停止 (F9)", style="Big.TButton", command=self.on_stop_click)
        self.btn_stop.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.btn_stop.state(["disabled"])

        row += 1
        self.lbl_status = ttk.Label(frm, text="就绪", style="Status.TLabel")
        self.lbl_status.grid(row=row, column=0, columnspan=2, sticky="w", pady=(8, 0))

        row += 1
        ttk.Label(
            frm,
            text="点「开始」后有 3 秒倒计时，请马上切到游戏窗口。F8 暂停 / 继续，F9 停止。",
            style="Hint.TLabel", justify="left").grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(6, 0))

        # ---------------- 日志 ----------------
        row += 1
        ttk.Separator(frm, orient="horizontal").grid(row=row, column=0, columnspan=2, sticky="ew", pady=10)

        row += 1
        logbar = ttk.Frame(frm)
        logbar.grid(row=row, column=0, columnspan=2, sticky="ew")
        logbar.columnconfigure(0, weight=1)
        ttk.Label(logbar, text="运行日志", style="Status.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(logbar, text="试按一次", width=10, command=self.on_test_once).grid(row=0, column=1, padx=(6, 0))
        ttk.Button(logbar, text="清空", width=6, command=self.clear_log).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(logbar, text="打开日志文件", width=14, command=self.open_log_folder).grid(row=0, column=3, padx=(6, 0))

        row += 1
        self.txt_log = tk.Text(frm, height=9, width=64, font=small_font, wrap="char",
                               state="disabled", relief="solid", borderwidth=1,
                               background="#fbfbfb", foreground="#303030")
        self.txt_log.grid(row=row, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        self.txt_log.tag_configure("INFO", foreground="#303030")
        self.txt_log.tag_configure("WARN", foreground="#a06000")
        self.txt_log.tag_configure("ERROR", foreground="#c01c28")
        sb = ttk.Scrollbar(frm, orient="vertical", command=self.txt_log.yview)
        sb.grid(row=row, column=2, sticky="ns", pady=(6, 0))
        self.txt_log.configure(yscrollcommand=sb.set)

        # 先让 tk 算完所有控件的所需尺寸，再把窗口锁死成这个大小，
        # 否则 resizable(False) 会锁在"还没放控件"的小尺寸上，界面被裁掉
        root.update_idletasks()
        root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())
        root.resizable(False, False)

    # ------------------------------------------------------------------ 绑定
    def on_bind_click(self) -> None:
        if self.capture is not None:
            self.cancel_capture("已取消绑定")
            return
        self.capture = ak.KeyCapture(ignore={ak.VK_F8, ak.VK_F9})
        self.capture_q = queue.Queue()
        self.capture_end = time.time() + CAPTURE_TIMEOUT
        self.btn_bind.config(text="请按键…")
        self.lbl_key.config(foreground="#a06000")
        self.var_key.set("请按下要连按的键")
        self.log("INFO", "等待按键…（按一下键盘上你要连按的那颗键，F8/F9 除外）")
        # 8 毫秒轮一次，不然手快点一下就漏了
        threading.Thread(target=self._capture_loop, args=(self.capture, self.capture_q),
                         daemon=True).start()

    def _capture_loop(self, cap: "ak.KeyCapture", out: "queue.Queue") -> None:
        while self.capture is cap and not self.quit:
            hit = cap.poll()
            if hit is not None:
                out.put(hit)
                return
            time.sleep(0.008)

    def cancel_capture(self, reason: str = "") -> None:
        if self.capture is None:
            return
        self.capture = None
        self.btn_bind.config(text="绑定按键…")
        self.lbl_key.config(foreground="#1a5fb4")
        if self.binding is None:
            self.var_key.set("（还没绑定）")
        else:
            self.var_key.set(self.binding[3])
        if reason:
            self.log("WARN", reason)

    def _poll_capture(self) -> None:
        if self.capture is None:
            return
        if time.time() > self.capture_end:
            self.cancel_capture("等太久没等到按键，已取消。再点一次「绑定按键…」")
            return
        try:
            hit = self.capture_q.get_nowait()
        except queue.Empty:
            return
        vk, scan, extended, name = hit
        self.binding = (vk, scan, extended, name)
        self.puncher = None
        self.capture = None
        self.btn_bind.config(text="重新绑定")
        self.lbl_key.config(foreground="#1a5fb4")
        self.var_key.set(name)
        self.log("INFO", f"已绑定：{name}  虚拟键码=0x{vk:02X}  扫描码=0x{scan:02X}"
                         f"{'  扩展键' if extended else ''}")

    def on_fill_title(self) -> None:
        title = ak.foreground_title().strip()
        if not title:
            messagebox.showinfo(APP_NAME, "现在读不到前台窗口标题，先把游戏窗口点到最前面再试。",
                                parent=self.root)
            return
        self.var_only.set(title)
        self.log("INFO", f"已填入当前前台窗口标题：{title}")

    def on_test_once(self) -> None:
        """立刻发一次，用来确认这条链路通不通（可以在记事本里试）。"""
        binding = self.binding
        if binding is None:
            messagebox.showwarning(APP_NAME, "请先点「绑定按键…」，按一下你要连按的那颗键。",
                                   parent=self.root)
            return
        vk, scan, extended, name = binding
        try:
            hold = max(0.005, float(self.var_hold.get()) / 1000.0)
        except ValueError:
            hold = 0.04
        try:
            ak.KeyPuncher(binding=(vk, scan, extended), hold_seconds=hold).tap()
            self.log("INFO", f"试按了一次「{name}」（系统已接受这次按键）")
            self.log("INFO", "如果目标程序里没反应：看下面「当前前台窗口」，或者用管理员身份重新打开本程序。")
        except Exception as e:
            self.log("ERROR", f"试按失败：{type(e).__name__}: {e}")
            messagebox.showerror(APP_NAME, f"按键发不出去：{e}\n\n已写进日志。", parent=self.root)

    # ------------------------------------------------------------------ 操作
    def on_start_click(self) -> None:
        self.start()

    def on_stop_click(self) -> None:
        self.stop()

    def _describe_target(self) -> None:
        """开始前把“现在到底谁在前台、权限够不够”写进日志，别人出问题就靠这段。"""
        title = ak.foreground_title()
        pid = ak.foreground_pid()
        exe = ak.process_exe(pid)
        name = os.path.basename(exe) if exe else "未知"
        self.log("INFO", f"当前前台窗口：{title or '(无标题)'} ｜ 进程 {name} (pid {pid})")
        if not pid:
            self.log("WARN", "现在没有前台窗口。")
        elif pid == os.getpid():
            self.log("WARN", "前台是本程序自己的窗口，这时一个键都不会发。请先切到游戏窗口。")
        elif not exe:
            self.log("WARN", "读不到目标进程信息——它很可能是「以管理员身份运行」的。"
                             "这种情况本程序也必须右键“以管理员身份运行”，否则系统会拦掉按键。")

    def start(self) -> None:
        if self.state in ("countdown", "running"):
            return
        if self.state == "paused":
            self.state = "running"
            self.log("INFO", "继续")
            return

        if self.binding is None:
            messagebox.showwarning(APP_NAME, "请先点「绑定按键…」，然后按一下你要连按的那颗键。",
                                   parent=self.root)
            return

        try:
            interval = float(self.var_interval.get())
            hold = float(self.var_hold.get())
            count = int(float(self.var_count.get() or 0))
        except ValueError:
            messagebox.showwarning(APP_NAME, "间隔、按住时长、次数 都必须是数字。", parent=self.root)
            return

        if interval < 10:
            messagebox.showwarning(APP_NAME, "间隔最少 10 毫秒，再快游戏也反应不过来。", parent=self.root)
            return

        vk, scan, extended, name = self.binding
        self.puncher = ak.KeyPuncher(binding=(vk, scan, extended),
                                     hold_seconds=max(0.005, hold / 1000.0))
        self.cfg = {
            "interval": interval / 1000.0,
            "count": max(0, count),
            "only": self.var_only.get().strip(),
            "mode": self.var_mode.get(),
        }
        self.presses = 0
        self._note_reason = None
        self.log("INFO", f"开始：键={name} 间隔={interval:g}ms 按住={hold:g}ms "
                         f"方式={'按住不放' if self.cfg['mode'] == 'hold' else '重复按'} "
                         f"次数={self.cfg['count'] or '不限'} "
                         f"过滤={self.cfg['only'] or '不过滤'}")
        self._describe_target()
        if self.cfg["only"]:
            self.log("INFO", f"只有标题包含「{self.cfg['only']}」的窗口在前台时才会按键。")

        self.countdown_end = time.time() + COUNTDOWN
        self.state = "countdown"
        if self.var_minimize.get():
            self.root.after(250, self._minimize)

    def pause(self) -> None:
        if self.state == "running":
            self.state = "paused"
            self.log("INFO", "已暂停（F8 继续 / F9 停止）")

    def stop(self) -> None:
        if self.state != "idle":
            self.log("INFO", f"已停止，共按了 {self.presses} 次")
        self.state = "idle"
        self.want_restore = True

    def _minimize(self) -> None:
        try:
            self.root.iconify()
        except Exception:
            pass

    def _restore_window(self) -> None:
        try:
            self.root.deiconify()
            self.root.lift()
        except Exception:
            pass

    def _safe_up(self) -> None:
        try:
            if self.puncher is not None:
                self.puncher.up()
        except OSError:
            pass

    def _on_close(self) -> None:
        self.quit = True
        self.state = "idle"
        self._safe_up()
        self.log("INFO", f"关闭程序（本次共按 {self.presses} 次）")
        if self._log_file is not None:
            try:
                self._log_file.close()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------------ 后台
    def _note(self, level: str, reason: str) -> None:
        """跳过发键的原因别刷屏：原因变了、或者过了 3 秒才再写一条。"""
        now = time.time()
        if reason == self._note_reason and now - self._note_at < 3.0:
            return
        self._note_reason, self._note_at = reason, now
        self.queue_log(level, reason)

    def _worker(self) -> None:
        hk = ak.Hotkeys([ak.VK_F8, ak.VK_F9])
        next_press = 0.0
        held = False
        my_pid = os.getpid()
        heartbeat = 0.0
        try:
            while not self.quit:
                if hk.pressed(ak.VK_F9):
                    self.queue_log("INFO", "收到 F9，停止")
                    self.stop()
                elif hk.pressed(ak.VK_F8):
                    if self.state in ("idle", "paused"):
                        self.want_start = True    # 交给界面线程，别在线程里碰 tkinter
                    else:
                        self.pause()

                st = self.state
                if st != "running" and held:
                    self._safe_up()
                    held = False

                if st == "countdown":
                    if time.time() >= self.countdown_end:
                        self.state = "running"
                        next_press = time.perf_counter()
                        heartbeat = time.time()
                        self._note_reason = None
                        self.queue_log("INFO", "倒计时结束，开始发键")
                    time.sleep(0.03)
                    continue

                if st != "running" or self.cfg is None:
                    time.sleep(0.03)
                    continue

                cfg = self.cfg
                # 绝不往自己的窗口里打键：前台是我们自己就等着
                if not self.allow_self and ak.foreground_pid() == my_pid:
                    if held:
                        self._safe_up()
                        held = False
                    next_press = time.perf_counter()
                    self._note("WARN", "前台是本程序自己的窗口，先暂停发键（切到游戏窗口就自动继续）")
                    time.sleep(0.1)
                    continue

                if cfg["only"] and cfg["only"].lower() not in ak.foreground_title().lower():
                    if held:
                        self._safe_up()
                        held = False
                    next_press = time.perf_counter()
                    self._note("WARN", f"前台窗口标题不含「{cfg['only']}」，暂停发键")
                    time.sleep(0.1)
                    continue

                if self._note_reason is not None:
                    self._note_reason = None
                    self.queue_log("INFO", "条件满足，继续发键")

                if cfg["count"] and self.presses >= cfg["count"]:
                    self.queue_log("INFO", f"已达到 {cfg['count']} 次，自动停止")
                    self.stop()
                    continue

                if cfg["mode"] == "hold":
                    if not held:
                        self.puncher.down()
                        held = True
                        self.queue_log("INFO", "已按住不放")
                    time.sleep(0.05)
                    continue

                now = time.perf_counter()
                if now < next_press:
                    time.sleep(min(0.008, next_press - now))
                    continue
                self.puncher.tap()
                self.presses += 1
                if self.presses == 1:
                    self.queue_log("INFO", "第一次按键已经发出去（系统接受）")
                if time.time() - heartbeat > 10:
                    heartbeat = time.time()
                    self.queue_log("INFO", f"运行中：已按 {self.presses} 次")
                next_press += cfg["interval"]
                if next_press < time.perf_counter():       # 卡顿之后不要补按
                    next_press = time.perf_counter() + cfg["interval"]
        except Exception as e:
            self.state = "idle"
            self.error = f"{type(e).__name__}: {e}"
            self.queue_log("ERROR", "发键线程出错：" + traceback.format_exc().strip())
        finally:
            self._safe_up()

    # ------------------------------------------------------------------ 刷新
    def _drain_log(self) -> None:
        for _ in range(50):
            try:
                level, msg = self.logq.get_nowait()
            except queue.Empty:
                return
            self.log(level, msg)

    def _tick(self) -> None:
        try:
            self._drain_log()
            if self.capture is not None:
                self._poll_capture()
            if self.want_start:                 # F8 在后台线程里按下的
                self.want_start = False
                self.start()
            if self.want_restore:
                self.want_restore = False
                self._restore_window()

            st = self.state
            # 没绑定按键不能开始；正在跑的时候也不许改绑定
            if self.capture is None:
                self.btn_bind.state(["disabled"] if st in ("countdown", "running") else ["!disabled"])
            if st == "countdown":
                left = max(0.0, self.countdown_end - time.time())
                self.lbl_status.config(text=f"{left:.0f} 秒后开始，请切到游戏窗口…")
                self.btn_start.state(["disabled"])
                self.root.title(f"{APP_NAME} v{VERSION} — {left:.0f} 秒后开始")
            elif st == "running":
                mode = "按住中" if (self.cfg and self.cfg["mode"] == "hold") else "连按中"
                self.lbl_status.config(text=f"{mode}，已按 {self.presses} 次")
                self.btn_start.config(text="暂停 (F8)")
                self.btn_start.state(["!disabled"])
                self.btn_stop.state(["!disabled"])
                self.root.title(f"{APP_NAME} v{VERSION} — 运行中")
            elif st == "paused":
                self.lbl_status.config(text=f"已暂停，按 F8 继续（已按 {self.presses} 次）")
                self.btn_start.config(text="继续 (F8)")
                self.btn_start.state(["!disabled"])
                self.btn_stop.state(["!disabled"])
                self.root.title(f"{APP_NAME} v{VERSION} — 已暂停")
            else:
                self.lbl_status.config(text="就绪" if self.binding else "先绑定按键，再开始")
                self.btn_start.config(text="开始 (F8)")
                self.btn_start.state(["!disabled"] if self.binding else ["disabled"])
                self.btn_stop.state(["disabled"])
                self.root.title(f"{APP_NAME} v{VERSION}")

            if self.error:
                msg, self.error = self.error, None
                messagebox.showerror(APP_NAME, f"出错了：{msg}\n\n已自动停止，详情见日志。",
                                     parent=self.root)
        except Exception:
            self.log("ERROR", "界面刷新出错：" + traceback.format_exc().strip())
        finally:
            self.root.after(100, self._tick)


def main() -> int:
    if already_running():
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showinfo(APP_NAME, "它已经在运行了，看任务栏。", parent=r)
            r.destroy()
        except Exception:
            pass
        return 0

    enable_dpi_awareness()
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
    except Exception:
        pass
    app = App(root)
    # tkinter 回调里的异常也别静默吞掉
    root.report_callback_exception = lambda *exc: app.log(
        "ERROR", "界面回调出错：" + "".join(traceback.format_exception(*exc)).strip())
    root.mainloop()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:             # 打包后没有控制台，出错得弹窗 + 写日志告诉用户
        try:
            with open(log_path(), "a", encoding="utf-8") as f:
                f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + "启动失败\n")
                f.write(traceback.format_exc() + "\n")
        except Exception:
            pass
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror(APP_NAME, f"启动失败：{exc}\n\n详情见 {log_path()}")
            r.destroy()
        except Exception:
            pass
        raise
