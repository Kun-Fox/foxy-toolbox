# Live2D 摇摆预演

浏览 `live2d` 拆层结果的小页面：把 `layers/` 里按层切好的 PNG 叠回同一块画布，用滑杆模拟「转头、歪头、摆身、呼吸」时各部件位移，检查分层有没有缺图或缝。**只是一个位移预演，不是 Cubism 的 ArtMesh / Deformer / 物理 / 关键帧**，真正的绑定与动画以 Cubism 工程为准。

## 启动

需要一个静态 HTTP 服务器（`fetch('layers.json')` 在 `file://` 下读不到）：

```bat
cd /d 本目录
python -m http.server 8791 --bind 127.0.0.1
```

然后打开 <http://127.0.0.1:8791/index.html>。也可以直接双击 `打开预览.cmd`（脚本会用 PATH 里的 `python`，没有会提示）。

## 文件

- `index.html`：Canvas 2D 预演器（滑杆、极限测试、图层开关都在里面）
- `layers.json`：画布尺寸与每层 `{name, file, x, y}` 列表
- `layers/`：23 个图层 PNG + 一个 `alpha-num.png` 数字覆盖层（见原 `layers.json`）
- `打开预览.cmd`：一键起本地服务器并打开页面

## 说明

- 这是 2026-12 给「261129 半身立绘」的那套拆层做的预演，所以 `layers.json` 里是当时的层名与位置。换一套拆层时，改 `layers.json` 即可。
- 只读 `layers/` 里的 PNG，不修改任何 PSD。
