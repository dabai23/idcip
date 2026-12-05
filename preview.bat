@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo 正在打包 dist ...
python build.py
if errorlevel 1 (
    echo.
    echo 打包失败：请先运行 run.bat 抓一次数据
    pause
    exit /b 1
)

echo.
echo 本地预览地址：http://127.0.0.1:8921/
echo 关掉这个黑窗口就停止。
echo.

start "" http://127.0.0.1:8921/
python -m http.server 8921 --directory dist