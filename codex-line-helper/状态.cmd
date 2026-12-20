@echo off
setlocal
chcp 65001 >nul
title Codex - v2rayN / status
echo.
echo   Codex  /  v2rayN    [ status ]
echo   ---------------------------------------
pushd "%~dp0" || goto :missing
if not exist "control.py" goto :missing
if not exist "watch.py" goto :missing
python.exe -c "import sys;sys.exit(sys.version_info < (3,8))" >nul 2>&1
if not errorlevel 1 (
  python.exe -B -X utf8 control.py status
  goto :done
)
py.exe -3 -c "import sys;sys.exit(sys.version_info < (3,8))" >nul 2>&1
if not errorlevel 1 (
  py.exe -3 -B -X utf8 control.py status
  goto :done
)
echo   未找到 Python 3.8 或更新版本。请检查 Python 和 PATH。
goto :fail
:missing
echo   请先完整解压 ZIP 文件，并保留同目录中的全部脚本。
:fail
set "rc=1"
goto :wait
:done
set "rc=%errorlevel%"
popd
:wait
echo.
echo   按任意键关闭本窗口。
pause >nul
exit /b %rc%
