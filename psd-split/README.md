# PSD 拆层 & 绑定小工具

给 Foxy 的 Live2D 立绘做「拆层 → 导出 PSD → 绑骨骼」过程中自己写的一堆脚本。大部分是 2026-11/12 那两天临时写的，**不是通用库**，每个脚本顶部都有说明，路径和层名按当时那版图写死。

## 依赖

- Python 3.10+，`pillow`、`numpy`、`psd-tools`（`pip install pillow numpy psd-tools`）
- Node.js 18+（只有 `psd2live-mcp.mjs`、`seethrough_cdp.mjs` 用到）
- `run_with_profile.ps1` 用你本机的 Edge/Chrome 打开 See-through 页面

## 脚本一览

| 文件 | 作用 |
| --- | --- |
| `psdwrite.py` | 自写的最小 PSD 写入器（8 位 RGBA、逐层记录、Layer & Mask 段、中文 `luni` 层名、`write_psd_tree` 用 `lsct` 建组）。机器没装 Photoshop 时用来拼分层 PSD。 |
| `split.py` | 按颜色阈值 + 锚点框把拆好的分层 PNG 重新切成部件（原 `psd-split` 拆层入口），输出 `layers/` 与 `layers.json`。 |
| `classify.py` / `organize.py` | 颜色分类与目录整理，配合 `split.py` 输出使用。 |
| `preview.py` | 按输出 `layers.json` 拼一张总览预览（整图 / 逐层 / 合成对比）。 |
| `inspect_psd.py` | 用 `psd-tools` 深查 PSD：图层树、bbox、颜色模式、不透明像素、空层、命名等。 |
| `mouth_rig.py` | 嘴部图层的绑定预处理（把嘴裁成可开合的部件）。 |
| `to_spec_granularity.py` | 把层归并成 PSD2Live 规范要求的粒度（`back hair` / `front hair` / `irides` / `face` 等）。 |
| `seethrough_client.py` | 调用 See-through（ModelScope 页面）的本地客户端（走真实已登录 Edge，非无头）。 |
| `seethrough_cdp.mjs` | 直接通过 Chrome DevTools Protocol 驱动 Edge 完成 See-through 提交与下载。 |
| `run_with_profile.ps1` | 用本机 Edge profile 打开网页的启动脚本。 |
| `psd2live-mcp.mjs` | PSD2Live MCP 的极简 JSON-RPC 客户端（列出工具、导入 PSD、导出 cmo3）。 |

## 用法

看每个文件开头的注释；常用流程是：

```bash
# 1) 查看 PSD
python inspect_psd.py xxx.psd

# 2) 分完层后重新生成预览
python preview.py

# 3) See-through / PSD2Live 的调用
node psd2live-mcp.mjs <tool> <json-args>
```

`psd-split` 需要你改里面的绝对路径和层名——那是给当时的立绘写的。
