@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "..\.venv\Scripts\python.exe" (
    echo 找不到 ..\.venv，請先在程式資料夾執行一次「開啟比對介面.bat」建立執行環境。
    pause
    exit /b 1
)
"..\.venv\Scripts\python.exe" 跑全部測試.py %*
echo.
pause
