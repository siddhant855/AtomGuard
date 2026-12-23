@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel% equ 0 (
  py -3 run.py
) else (
  python run.py
)
if errorlevel 1 (
  echo.
  echo If Python was not found, install Python 3.12 for Windows and add it to PATH.
  echo If port 8000 is occupied, run python run.py --port 8100 in this folder.
  pause
)
