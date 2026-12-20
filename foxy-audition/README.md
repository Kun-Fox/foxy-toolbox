# Foxy 语音试听

给 Foxy 选语音时用的纯静态试听页：把同一句或同一批台词用不同 TTS（Azure Speech 的不同音色/风格/音高、本地 GPT-SoVITS 的不同采样参数）念出来，并排比较。

## 打开

双击 `打开试听.bat`（就是打开 `index.html`），或直接用浏览器打开 `index.html`。不需要服务器。

## 目录

- `index.html`：试听页（选项卡、播放器、盲听测试都在这里）
- `azure-live/`、`azure-pitch/`：Azure 音色/风格、音高对比的 wav 与 `meta.json`
- `gpt/`：GPT-SoVITS 不同采样参数（温度/重复惩罚/语速等）的输出与 `meta.json`
- `blind/`：盲听测试页与匿名音频（`data.json` 记录映射）
- `*.wav`：零星试听样音（如 `azure-xiaomo-happy.wav`、`azure-xiaomo-pitch-minus6.wav` 等）
- `打开试听.bat`：打开页面

## 说明

音频是 2026-12 试音时生成的，脚本和在用的工作台不在这里（见仓库里的 `foxy-voice-lab` 与 `foxy-voice-studio`）。换音色时直接改目录和 `meta.json` 即可。
