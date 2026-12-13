@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 exit /b 1
where py >nul 2>&1
if errorlevel 1 (
  python scripts\install_desktop.py %*
) else (
  py -3 scripts\install_desktop.py %*
)
if errorlevel 1 (
  echo Installation or removal did not finish. Check messages above.
  pause
  exit /b 1
)
