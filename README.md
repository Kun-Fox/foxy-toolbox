# Foxy Toolbox

Foxy 开发过程中写的一些小工具、调试页和原型——不在正式插件/应用仓库里的那些。

有些是给 Live2D 造素材用的，有些是给语音调参用的，也有通用的命令行小玩具。大多是一次性写出来的自用工具，**路径和依赖按当时的本机环境写死，换机器时要自己改**。

## 目录

| 目录 | 是什么 | 怎么跑 |
| --- | --- | --- |
| [`codex-line-helper`](codex-line-helper/README.md) | Codex 连续网络重试时，在 v2rayN 的四个指定日本节点间轮换。 | Windows + Python 3.8+，双击 `启动.cmd`、`状态.cmd` 或 `停止.cmd` |
| [`image-edit-webui`](image-edit-webui/README.md) | 本地图像编辑台：上传参考图、蒙版局部重绘、多图参考、发色锚定。支持 OpenAI 兼容中转。 | Node ≥18，零依赖；双击 `start.cmd` 或 `node server.mjs`，访问 `http://127.0.0.1:7788` |
| [`live2d-preview`](live2d-preview/README.md) | Live2D 分层「摇摆预演」页：读取 `layers.json`，滑杆驱动各部件位移，开关图层看缺缝。**只是预演，不是 Cubism 工程**。 | 需要起一个静态服务器；双击 `打开预览.cmd` 或 `python -m http.server` |
| [`psd-split`](psd-split/README.md) | 自写 PSD 写入/拆层脚本、PSD 检查与预览、嘴巴绑定、See-through 自动拆层客户端、PSD2Live MCP 小客户端。 | Python + Pillow/numpy/psd_tools；每个脚本顶部有说明 |
| [`foxy-voice-lab`](foxy-voice-lab/README.md) | Foxy 声音调音台：Edge TTS 试听不同音色/语速/音高，生成 Azure SSML。 | `python server.py`，访问 `http://127.0.0.1:7788`（需 `edge-tts`） |
| [`foxy-voice-studio`](foxy-voice-studio/README.md) | Foxy 声音工作台：同一句台词对比 Azure Speech 与本地 GPT-SoVITS（含采样参数）。 | `python server.py`，访问 `http://127.0.0.1:7789` |
| [`foxy-audition`](foxy-audition/README.md) | 纯静态的语音试听页：Azure 音色/风格对比、GPT-SoVITS 试听、盲听测试。 | 双击 `打开试听.bat` 或直接打开 `index.html` |
| [`auto-key`](auto-key/README.md) | 连按/按住键盘按键的小工具（Windows，tkinter GUI + CLI，PyInstaller 打包）。 | 双击 `启动.bat`，或 `python gui.py`；仓库里附带打包好的 `dist/连按键盘-v1.3.zip` |
| [`foxy-desktop`](foxy-desktop/README.md) | 「Foxy 独立桌面版」的源码：Electron 壳 + 自写宿主，把原 DSH 六个插件当作普通 Node 模块加载。 | 需要 Electron 模板和原插件源码；构建说明见目录内 README |

## 没有放进来/已单独成仓的东西

- 正式插件（`koishi-plugin-*`、`dsh-foxy*`、`Foxy-OCR`、`Foxy-OS`、`FoxyQQ` 等）都在各自的仓库里，不在这里。
- `*.psd`、立绘图片、语音数据集、测试输出截图等大文件没有归档。
- 各工具里如果出现了本机盘符路径（`F:\kunfox\...`、`D:\Documents\...`），需要按自己的环境改。

## 密钥与隐私

仓库里不包含任何 API Key、QQ/微博 Cookie、token。`image-edit-webui` 的密钥放在本地 `config.local.js`（被 `.gitignore` 忽略），模板见 `public/config.local.example.js`；语音工具通过环境变量或页面输入读取 Azure Key / GPT-SoVITS 地址。

## 许可

自用工具集合，随各原项目（如有）的许可；未另外声明。
