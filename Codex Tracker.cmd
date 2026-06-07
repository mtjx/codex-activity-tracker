@echo off
setlocal
cd /d "%~dp0"

if exist "F:\Anaconda3\envs\codex-tracker\python.exe" (
  "F:\Anaconda3\envs\codex-tracker\python.exe" -m codex_tracker.desktop
  exit /b %ERRORLEVEL%
)

where conda >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  conda run -n codex-tracker python -m codex_tracker.desktop
  exit /b %ERRORLEVEL%
)

python -m codex_tracker.desktop
