@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python scripts\cleaner.py %*
) else (
  py -3 scripts\cleaner.py %*
)
if errorlevel 1 pause
