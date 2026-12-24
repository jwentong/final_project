@echo off
cd /d "%~dp0.."
if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" (
  "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" frontend\app.py
) else (
  python frontend\app.py
)
pause