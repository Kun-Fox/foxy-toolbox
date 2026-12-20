@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3 not found. Install it and add python.exe to PATH, or run:
  echo         python -m http.server 8791 --bind 127.0.0.1
  pause
  exit /b 1
)
start "" /min python -m http.server 8791 --bind 127.0.0.1
timeout /t 2 >nul
start "" "http://127.0.0.1:8791/index.html"
echo.
echo ============================================
echo  Foxy sway preview
echo  http://127.0.0.1:8791/index.html
echo  The minimized Python window keeps the server alive.
echo  Close it when you are done.
echo ============================================
timeout /t 8 >nul
exit
