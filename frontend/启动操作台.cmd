@echo off
cd /d "%~dp0.."
python frontend\console.py --open
if errorlevel 1 pause
