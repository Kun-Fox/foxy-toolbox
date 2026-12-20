# Foxy 独立桌面版（源码）

不用 DeepSeek Harness（DSH）运行时，把原来的六个 DSH 侧 Foxy 插件（`dsh-foxy`、`dsh-foxy-memory`、`dsh-foxy-bili`、`dsh-foxy-weibo`、`dsh-foxy-game`、`dsh-foxy-oopz`）当作普通 Node 模块加载，加上一层自写的极简 Cordis 风格上下文与 HTTP 路由，再套 Electron 壳。

成品安装包和更新包在 [Kun-Fox/dsh-foxy](https://github.com/Kun-Fox/dsh-foxy/releases) 的 Release 里；这里只归档源文件。

## 目录

- `main.js`：Electron 主进程。数据目录默认放在 exe 同级的 `data/`（`electron/` 存放浏览器用户数据、`home/` 是 DSH_HOME 等价目录、`logs/` 放日志），首次启动从 `~/.dsh` 拷贝 `foxy*` 设置与记忆；启动自写宿主，等端口就绪后打开窗口。支持 `--no-sandbox --disable-gpu` 启动参数。
- `host/context.js`：极简 Cordis 风格上下文（`ctx.logger`、`ctx.get/set/provide`、`ctx.inject`、`ctx.plugin`、`ctx.effect`、`ctx.on`、`ctx.emit`）。
- `host/server.js`：宿主入口。加载六个插件的 `apply()`，提供 `connection.fetch.register` 路由表与静态页面。
- `host/chat.js`：自写的对话页后端（系统提示读取 Foxy 人设 preset、注入记忆上下文、调用 OpenAI 兼容 `/chat/completions`、写回历史）。
- `host/import.js`：首次启动时把 `~/.dsh` 下 `foxy`、`foxy-bili`、`foxy-weibo`、`foxy-game`、`foxy-oopz` 复制到本应用数据目录。
- `web/`：顶栏（对话/控制台）+ 对话页 + 控制台页（加载各插件的 `lib/client.js` 网页，提供 `window.__FOXY_CONSOLE__` 与 `window.__ModuleLoader__` 两个兼容层）。`vendor/` 里是 React 18.3.1 UMD 副本。
- `build.ps1`：打包脚本。需要工作区里有 `dsh-foxy*` 六个插件仓库和 Electron 模板目录 `.standalone-build/el-fresh`；默认把结果输出到 `.foxy-app/dist/Foxy`。脚本里的旧图标路径也按原来的机器环境写死，缺了会跳过。

## 构建（原开发机）

```powershell
.\build.ps1
```

需要：

1. 同级的六个插件目录（默认在脚本上一级父目录下），或先改 `build.ps1` 里的 `$ws`。
2. Electron 44.x 的模板目录（仅含 `electron.exe` 与 `resources/`，即 `el-fresh`）。
3. 可选：旧版本图标 `icon.png` / `icon.ico`。

打出来的目录直接是 `Foxy.exe` + `resources/app/`，无需联网下载任何东西（`Foxy.exe --no-sandbox --disable-gpu`）。

## 说明与限制

- 这份源码是 2026-12-17 那版，之后插件各自继续更新；`build.ps1` 在构建时会从工作区插件仓库同步最新文件。
- Foxy 的「工具权限 / 运行时上下文」这类依赖 DSH 原生会话能力的开关，在这个独立版里不会生效（没有 DSH agent），对话页仅提供人设 + 记忆上下文 + 直接 Chat Completions。
- 网页控制台里有些按钮依赖 DSH 原生能力（例如调用 DSH 工具的调用方式），在独立版中会回退到插件自己的直连 API 分支；图片/语音等能力沿用各插件配置。
- 首次启动会把 `~/.dsh` 的设置拷进来，之后本应用只读写自己的 `data/home/`；不会改原来的 `~/.dsh`。
