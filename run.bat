@echo off
chcp 65001 >nul
cd /d "%~dp0"
python idcip.py --out out %*
if errorlevel 1 pause