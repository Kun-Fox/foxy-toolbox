param(
  [string]$OutDir = "D:\Documents\deepseek-harness\default-workspace\.foxy-app\dist\Foxy",
  [string]$ZipPath = ""
)

$ErrorActionPreference = 'Stop'
$src = $PSScriptRoot
$ws = Split-Path $src -Parent
$template = Join-Path $ws '.standalone-build\el-fresh'
if (-not (Test-Path $template)) { throw "缺少 Electron 模板：$template" }

# 从工作区同步最新插件（构建时自动跟仓库一致）
$pluginsSrc = Join-Path $src 'plugins'
New-Item -ItemType Directory -Force -Path $pluginsSrc | Out-Null
foreach ($name in @('dsh-foxy', 'dsh-foxy-memory', 'dsh-foxy-bili', 'dsh-foxy-weibo', 'dsh-foxy-game', 'dsh-foxy-oopz')) {
  $repo = Join-Path $ws $name
  if (-not (Test-Path $repo)) { Write-Host "插件仓库不存在，跳过：$name"; continue }
  $dst = Join-Path $pluginsSrc $name
  robocopy $repo $dst /MIR /XD .git /NFL /NDL /NJH /NJS /NP | Out-Null
  if ($LASTEXITCODE -ge 8) { throw "同步插件失败：$name (robocopy exit $LASTEXITCODE)" }
}

# 准备输出目录
if (Test-Path $OutDir) { Remove-Item $OutDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
robocopy $template $OutDir /E /XD .git /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "复制 Electron 模板失败 (robocopy exit $LASTEXITCODE)" }
$exe = Join-Path $OutDir 'electron.exe'
if (Test-Path $exe) { Move-Item $exe (Join-Path $OutDir 'Foxy.exe') -Force }
Remove-Item (Join-Path $OutDir 'resources\default_app.asar') -ErrorAction SilentlyContinue

$appRes = Join-Path $OutDir 'resources\app'
New-Item -ItemType Directory -Force -Path $appRes | Out-Null
foreach ($item in @('package.json', 'main.js', 'host', 'web', 'plugins')) {
  Copy-Item (Join-Path $src $item) (Join-Path $appRes $item) -Recurse -Force
}
Copy-Item (Join-Path $src 'web\vendor') (Join-Path $appRes 'web\vendor') -Recurse -Force

# 图标
$oldIcon = 'F:\kunfox\Foxy\Foxy桌面版\icon.png'
if (Test-Path $oldIcon) {
  Copy-Item $oldIcon (Join-Path $appRes 'web\favicon.png') -Force
  Copy-Item $oldIcon (Join-Path $OutDir 'icon.png') -Force
}
$oldIco = 'F:\kunfox\Foxy\Foxy桌面版\icon.ico'
if (Test-Path $oldIco) { Copy-Item $oldIco (Join-Path $OutDir 'icon.ico') -Force }

# 启动脚本与说明
$bat = @'
@echo off
setlocal
cd /d "%~dp0"
set ELECTRON_RUN_AS_NODE=
start "" "%~dp0Foxy.exe" --no-sandbox --disable-gpu %*
'@
Set-Content -Path (Join-Path $OutDir '启动 Foxy.bat') -Value $bat -Encoding ASCII

$readme = @'
Foxy 独立桌面版 1.0.0

这是完全独立运行的 Foxy：不需要 DeepSeek Harness，也不需要 DSH 插件环境。
双击「启动 Foxy.bat」即可。

包含的功能：
- 对话：直接使用 DeepSeek / OpenAI 兼容接口，读取 Foxy 人设（foxy3）与长期记忆
- 控制台：Foxy 核心、B站、微博、记忆、OOPZ、游戏 六个功能面板

数据都在程序目录的 data 下（首次启动会从 ~/.dsh 自动导入原有设置与记忆）：
- data\home\foxy          Foxy 设置、人设、记忆
- data\home\foxy-bili     B站插件设置
- data\home\foxy-weibo    微博插件设置
- data\home\foxy-game     游戏插件设置
- data\home\foxy-oopz     OOPZ 插件设置
- data\home\foxy-desktop  对话记录与对话模型设置
- data\logs               启动日志

模型 API Key：优先使用「模型设置」里保存的；没有时自动沿用 B站/微博插件里已配置的 llmApiKey。
如果 Koishi 的 Foxy 记忆服务（5140）没有启动，可以在「记忆」面板里改用本地记忆或启动 Koishi。
'@
Set-Content -Path (Join-Path $OutDir '使用说明.txt') -Value $readme -Encoding UTF8

if ($ZipPath) {
  New-Item -ItemType Directory -Force -Path (Split-Path $ZipPath -Parent) | Out-Null
  if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
  # 用 .NET 压缩，速度快且不依赖额外工具
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  [System.IO.Compression.ZipFile]::CreateFromDirectory($OutDir, $ZipPath, [System.IO.Compression.CompressionLevel]::Optimal, $true)
}
Write-Host "构建完成：$OutDir"
