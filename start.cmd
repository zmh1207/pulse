@echo off
REM Pulse launcher for Windows (double-click friendly).
REM It calls start.ps1 with -ExecutionPolicy Bypass so no system setting is changed.
REM Extra args are passed through, e.g.:
REM   start.cmd -Port 9000 -WebPort 4000
REM   start.cmd -CheckOnly      (environment check only, starts nothing)
setlocal
cd /d "%~dp0"

where powershell >nul 2>nul
if errorlevel 1 (
  echo [ERROR] powershell.exe not found. Use start.sh with Git Bash instead.
  pause
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [EXIT] code %RC%
  echo [EXIT] Full log: .dev-logs\startup.log
  echo [EXIT] If you pressed Ctrl+C to stop Pulse, this is expected.
  pause
)
endlocal
