@echo off
setlocal
title Foxy 图像编辑台
cd /d "%~dp0"

where node >nul 2>nul || goto :nonode

REM 代理优先级：先看环境变量，再读 Windows 系统代理（设置里的那个）
set "FOXY_PROXY=%HTTPS_PROXY%"
if not defined FOXY_PROXY set "FOXY_PROXY=%HTTP_PROXY%"
if defined FOXY_PROXY goto :haveproxy

set "PROXY_ENABLE="
for /f "tokens=2,*" %%a in ('reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyEnable 2^>nul ^| findstr /i "ProxyEnable"') do set "PROXY_ENABLE=%%b"
if /i not "%PROXY_ENABLE%"=="0x1" goto :noproxy

set "FOXY_PROXY="
for /f "tokens=2,*" %%a in ('reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyServer 2^>nul ^| findstr /i "ProxyServer"') do set "FOXY_PROXY=%%b"
if not defined FOXY_PROXY goto :noproxy

:haveproxy
echo %FOXY_PROXY%| findstr /i "://" >nul
if errorlevel 1 set "FOXY_PROXY=http://%FOXY_PROXY%"
set "HTTP_PROXY=%FOXY_PROXY%"
set "HTTPS_PROXY=%FOXY_PROXY%"
set "NODE_USE_ENV_PROXY=1"
echo.
echo   检测到系统代理：%FOXY_PROXY%
goto :run

:noproxy
set "NODE_USE_ENV_PROXY=1"
echo.
echo   没有检测到系统代理，将直连。

:run
echo   正在启动，浏览器访问 http://127.0.0.1:7788
echo   关闭这个窗口即可停止。
echo.
node server.mjs
echo.
echo   服务已停止。
pause
exit /b 0

:nonode
echo.
echo   没找到 node，请先安装 Node.js 18 或更高版本。
echo.
pause
exit /b 1