# 连按键盘

Windows 下连按 / 按住键盘按键的小工具。纯 Python 标准库（`ctypes` 调 Win32 `SendInput` + `tkinter` 界面），无第三方依赖。给游戏、重复输入等需要持续按键的场景用。

## 使用

**图形界面**：双击 `启动.bat`，或 `python gui.py`。选按键、间隔、按住时长、窗口过滤，F8 开始/暂停，F9 退出。

**命令行**：

```bat
python auto_key.py 空格 100              每 100 毫秒按一次空格
python auto_key.py f 500 --hold 150      F 键每 500 毫秒一次，每次按住 150 毫秒
python auto_key.py w 50 --only 游戏名     只在标题含“游戏名”的窗口位于前台时才按键
python auto_key.py space 0 --mode hold   一直按住空格不放
python auto_key.py 1 30 --count 100      连按 1 键 100 次后自动停止
```

热键（全局）：`F8` 开始/暂停，`F9` 退出。

## 文件

- `auto_key.py`：命令行 + 核心（Win32 `SendInput`）
- `gui.py`：tkinter 图形界面
- `启动.bat`：启动 GUI
- `dist/连按键盘-v1.3.zip`：PyInstaller 打包好的免 Python 版本（解压后运行 exe）
- `连按键盘.spec` / `make_icon.py` / `key.ico`：打包配置与图标生成
- `test_gui_logic.py`：GUI 逻辑小测试

## 注意

- 游戏以管理员权限运行时，本工具也要用管理员权限运行，否则按键会被 UIPI 拦掉。
- 少数只认 Raw Input / 反作弊严格的游戏，系统级 `SendInput` 也会被忽略，这类只能上硬件方案（Arduino / KMBox），软件无解。
- 只支持 Windows。
