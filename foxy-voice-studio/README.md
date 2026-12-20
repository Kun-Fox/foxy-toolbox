# Foxy 声音工作台

本地网页，用同一句台词对比：

- **Azure Speech**：晓伊 / 晓墨 / 晓晓 / 晓涵，style、styledegree、rate、pitch、volume；
- **GPT-SoVITS**：你训练的 Foxy e8 + GPT e14，参考音频/文本/切句方式可调。

## 启动

双击 `启动 Foxy 声音工作台.bat`，或：

```powershell
cd D:\Documents\deepseek-harness\default-workspace\foxy-voice-studio
python server.py
```

浏览器打开 `http://127.0.0.1:7789`。

## Azure Key

两种方式：

1. 在页面「Azure Speech Key」里填，直接生成；
2. 启动前设置环境变量：

```powershell
$env:AZURE_SPEECH_KEY = "你的 key"
$env:AZURE_SPEECH_REGION = "eastasia"
python server.py
```

Key 只存在当前页面/进程内存，**不写 settings.json、不写 localStorage**。刷新页面后手动填的 Key 会丢，这是故意的。

## GPT-SoVITS

先启动本地 API：

```powershell
cd F:\kunfox\gptsovits\GPT-SoVITS-v2pro-20250604-nvidia50
.\runtime\python.exe -s api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS\configs\tts_infer_foxy_gpt.yaml
```

页面默认 `http://127.0.0.1:9880`，不需要联网。

参考音频默认取 `foxy-dataset\dataset\wav48\foxy_0001.wav`；下拉里已放好平静/温柔/开心/撒娇/害羞/认真/生气几种参考，想试不同语气优先换参考，而不是先重训。

### 高级采样

“高级采样”里可以调：

- `temperature`：越低越稳、噪音少但更平；0.7–0.9 降噪，1.1–1.3 更活但可能更飘。
- `top_k` / `top_p`：默认 15 / 1.0；降 `top_k` 到 8–12 可减少小噪音。
- `speed_factor`：1.05–1.10 更利落，太高会赶。
- `fragment_interval`：0.25–0.35 控制句间停顿；断气可试 0.35。
- `repetition_penalty`：1.3–1.4 减少重复，太高会咬字怪。

“高能参考参数”会套一组偏活泼的采样，但仍建议手动换成开心/撒娇的参考音频；参考音频决定音色和一部分情绪，采样只微调。

## 说明

- Azure 走官方 REST，输出 48kHz WAV；
- GPT-SoVITS 走 `/tts`，输出 WAV；
- 两边都支持下载；底部 A/B 卡片同步播放；
- 不保存历史音频；关掉页面/进程即清空；
- Azure 输出用于训练模型前，请自行确认语音条款、角色/声优授权。

## 常见错误

- `Azure 401`：Key 或 region 不对；
- `GPT-SoVITS 500`：API 未启动，或 `tts_infer_foxy_gpt.yaml` 里的模型路径不对；
- 参考音频不存在：手动输入绝对路径，确认是 wav/mp3/flac。
