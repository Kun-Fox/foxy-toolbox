@echo off
rem Keep this file ASCII-only: cmd.exe reads .bat byte-wise with the OEM codepage,
rem so Chinese text here would be garbled. All Chinese messages come from Python.
cd /d "%~dp0"
title auto key

where python >nul 2>nul
if errorlevel 1 goto try_py
python "%~dp0auto_key.py" %*
goto done

:try_py
where py >nul 2>nul
if errorlevel 1 goto no_python
py -3 "%~dp0auto_key.py" %*
goto done

:no_python
echo [ERROR] Python 3 not found.
echo Install Python 3 from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" during setup.

:done
echo.
pause
