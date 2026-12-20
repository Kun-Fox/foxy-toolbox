# -*- coding: utf-8 -*-
"""界面逻辑自检（不开真键盘、不往外发真按键）

用假的 KeyPuncher 顶替真的发送函数，验证：
  1. 绑定按键 → 开始 → 倒计时 → 按够次数自动停
  2. 暂停后确实不发键，继续后接着发
  3. 日志文件有内容
  4. 键位名字/扫描码取对了
运行：python test_gui_logic.py
"""

import os
import time
import tkinter as tk

import auto_key as ak

TAPS = []
DOWNS = []


class FakePuncher:
    def __init__(self, spec=None, hold_seconds=0.04, binding=None):
        self.binding = binding
        self.is_down = False

    def tap(self):
        TAPS.append(time.time())

    def down(self):
        if not self.is_down:
            self.is_down = True
            DOWNS.append(time.time())

    def up(self):
        self.is_down = False


def pump(root, seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def main():
    import gui

    ok = True

    # ---- 1. 键位名字与扫描码 ----
    vk, scan, ext = ak.key_binding(0x20)
    name = ak.key_name(vk, scan, ext)
    print(f"空格键 → vk=0x{vk:02X} scan=0x{scan:02X} ext={ext} name={name!r}")
    if scan != 0x39:
        print("   !! 空格的扫描码应该是 0x39")
        ok = False
    vk2, scan2, ext2 = ak.key_binding(0x26)          # 上方向键
    print(f"上方向键 → vk=0x{vk2:02X} scan=0x{scan2:02X} ext={ext2} name={ak.key_name(vk2, scan2, ext2)!r}")
    if not ext2:
        print("   !! 方向键应该是扩展键")
        ok = False

    # ---- 2. 没按键的时候 capture 必须返回 None ----
    cap = ak.KeyCapture(ignore={ak.VK_F8, ak.VK_F9})
    if cap.poll() is not None:
        print("   !! 刚建好的 capture 不该立刻返回结果（除非你真的按着键盘）")
        ok = False

    # ---- 2b. 模拟“按下 A 键”，capture 要认出来（不真发按键） ----
    real_get = ak.user32.GetAsyncKeyState
    pressed = {"vk": None}

    def fake_get(vk):
        return 0x8000 if pressed["vk"] == vk else 0

    ak.user32.GetAsyncKeyState = fake_get
    try:
        cap2 = ak.KeyCapture(ignore={ak.VK_F8, ak.VK_F9})
        pressed["vk"] = None
        cap2.poll()
        pressed["vk"] = 0x41            # 这一下才是“刚按下”
        hit = cap2.poll()
        print(f"模拟按下 A 键 → {hit}")
        if not hit or hit[0] != 0x41 or hit[3] != "A":
            print("   !! 没认出 A 键")
            ok = False
        pressed["vk"] = 0x77            # F8 是热键，要跳过
        if cap2.poll() is not None:
            print("   !! F8 不该被当成绑定的键")
            ok = False
        pressed["vk"] = 0x01            # 鼠标左键也要跳过
        if cap2.poll() is not None:
            print("   !! 鼠标键不该被绑定")
            ok = False
    finally:
        ak.user32.GetAsyncKeyState = real_get

    # ---- 3. 开始 / 倒计时 / 按够次数自动停 ----
    ak.KeyPuncher = FakePuncher
    gui.ak.KeyPuncher = FakePuncher

    root = tk.Tk()
    root.withdraw()
    app = gui.App(root)
    app.allow_self = True
    app.binding = (0x20, 0x39, False, "空格")
    app.var_key.set("空格")
    app.var_interval.set("100")
    app.var_hold.set("40")
    app.var_count.set("5")
    app.var_mode.set("tap")
    app.var_only.set("")
    app.var_minimize.set(False)

    gui.COUNTDOWN = 0.6
    app.start()
    if app.state != "countdown":
        print(f"   !! 点开始后状态应该是 countdown，实际 {app.state}")
        ok = False
    pump(root, 1.2)
    pump(root, 1.6)
    print(f"倒计时+运行后：state={app.state} 已按={app.presses} 假发送次数={len(TAPS)}")
    if app.presses != 5 or len(TAPS) != 5:
        print("   !! 应该正好按 5 次（最多按几次=5）")
        ok = False
    if app.state != "idle":
        print(f"   !! 按够次数后应该自动回到 idle，实际 {app.state}")
        ok = False

    # ---- 4. 暂停 / 继续 ----
    TAPS.clear()
    app.var_count.set("0")
    app.state = "idle"
    app.start()
    pump(root, 1.4)
    app.pause()
    n_at_pause = len(TAPS)
    pump(root, 0.6)
    print(f"暂停前发了 {n_at_pause} 次，暂停 0.6 秒后发了 {len(TAPS)} 次（应该一样）")
    if len(TAPS) != n_at_pause:
        print("   !! 暂停期间还在发键")
        ok = False
    app.state = "paused"
    app.start()                     # 暂停状态下点开始 = 继续
    pump(root, 0.5)
    print(f"继续后发了 {len(TAPS)} 次（应该比 {n_at_pause} 多）")
    if len(TAPS) <= n_at_pause:
        print("   !! 继续之后没恢复发键")
        ok = False
    app.stop()
    pump(root, 0.3)

    # ---- 5. 日志文件 ----
    size = os.path.getsize(gui.log_path()) if os.path.exists(gui.log_path()) else 0
    print(f"日志文件：{gui.log_path()}  {size} 字节")
    if size <= 0:
        print("   !! 日志文件是空的")
        ok = False
    tail = app.txt_log.get("1.0", "end").strip().splitlines()[-3:]
    print("界面日志最后几行：")
    for line in tail:
        print("   " + line)

    app._on_close()
    print("\n[PASS]" if ok else "\n[FAIL]")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
