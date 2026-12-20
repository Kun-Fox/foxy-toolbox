# 等用户关掉 Edge 后，把登录态复制到临时 profile，跑 See-through，结束后销毁副本。
# 用法: powershell -File run_with_profile.ps1 -Src <图片> -Out <输出目录>
param(
  [string]$Src = 'F:\kunfox\Foxy\live2d\拆层\seethrough输入-白底.png',
  [string]$Out = 'F:\kunfox\Foxy\工具\psd-split\out',
  [int]$WaitMinutes = 20
)

$ErrorActionPreference = 'Stop'
$edgeBase = Join-Path $env:LOCALAPPDATA 'Microsoft\Edge\User Data'
$srcCookies = Join-Path $edgeBase 'Default\Network\Cookies'
$srcState = Join-Path $edgeBase 'Local State'
$profile = Join-Path $env:TEMP ('edge-ms-' + [guid]::NewGuid().ToString('N').Substring(0, 8))

function Log($m) { "{0} {1}" -f (Get-Date -Format 'HH:mm:ss'), $m }

function Try-Copy($src, $dst) {
  try {
    [System.IO.File]::Copy($src, $dst, $true)
    return $true
  } catch { return $false }
}

Log "等待 Edge 关闭（最多 $WaitMinutes 分钟，每 5 秒试一次）…"
$deadline = (Get-Date).AddMinutes($WaitMinutes)
$got = $false
while ((Get-Date) -lt $deadline) {
  $probe = Join-Path $env:TEMP 'cookies_probe.tmp'
  if (Try-Copy $srcCookies $probe) { Remove-Item $probe -Force -ErrorAction SilentlyContinue; $got = $true; break }
  Start-Sleep -Seconds 5
}
if (-not $got) { Log '等了很久 Edge 还没关，放弃。'; exit 2 }

Log 'Edge 已关闭，开始复制登录态'
New-Item -ItemType Directory -Path (Join-Path $profile 'Default\Network') -Force | Out-Null
if (-not (Try-Copy $srcCookies (Join-Path $profile 'Default\Network\Cookies'))) { Log '复制 Cookies 失败'; exit 3 }
if (-not (Try-Copy $srcState (Join-Path $profile 'Local State'))) { Log '复制 Local State 失败（可能影响解密）' }
Log '登录态已复制到临时 profile'

try {
  Push-Location 'F:\kunfox\Foxy\工具\psd-split'
  Log '启动浏览器执行拆分…'
  & node seethrough_cdp.mjs $Src $Out $profile
  $code = $LASTEXITCODE
  Log "子进程退出码 $code"
} finally {
  Pop-Location
  # 销毁含登录态的副本
  if (Test-Path $profile) {
    for ($i = 0; $i -lt 5; $i++) {
      try { Remove-Item $profile -Recurse -Force -ErrorAction Stop; break } catch { Start-Sleep -Seconds 2 }
    }
    Log ('临时 profile 已销毁: ' + (-not (Test-Path $profile)))
  }
}
exit $code
