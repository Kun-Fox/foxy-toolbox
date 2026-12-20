# Foxy 声音调音台

给 Foxy 调 Xiaoyi 的本地试听页。双击 `启动 Foxy 声音调音台.bat`，浏览器会自动打开：

```text
http://127.0.0.1:7788
```

## 能调什么

- 音色：Xiaoyi / Xiaoxiao / Xiaohan / Xiaomo / Xiaomeng
- `rate` 语速：`-30%` 到 `+30%`
- `pitch` 音高：`-10Hz` 到 `+10Hz`
- `volume` 音量：`-30%` 到 `+30%`
- 快捷语气：日常 / 撒娇 / 开心 / 安慰 / 认真
- 生成 Azure SSML：含 `style` / `styledegree`，复制到 Azure Speech Studio 使用

## 注意

- 试听走微软 **Edge TTS**，免费、不扣 Azure 额度。
- Edge 不支持 `style` / `styledegree`；这两个参数只有 Azure 神经语音生效。页面里的 SSML 是给 Azure 用的。
- 音频只在内存里临时生成，不落盘。
- 依赖已安装在当前 Python：

```powershell
python -m pip install --user edge-tts
```

## 文件

- `server.py`：本地 HTTP 服务和 Edge TTS 接口
- `index.html`：调音台页面
- `启动 Foxy 声音调音台.bat`：一键启动
