@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 打包「報廢需求單比對」exe ...
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv || python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
)
".venv\Scripts\python.exe" -m pip install -q pyinstaller
if exist "發佈" rmdir /s /q "發佈"
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --log-level WARN ^
  --name "報廢需求單比對" --icon "%~dp0icon.ico" --add-data "%~dp0icon.ico;." ^
  --collect-all winrt --collect-data docx --hidden-import "報廢比對" --hidden-import "標籤" --paths . ^
  --workpath build --specpath build --distpath "發佈" 比對介面.py
if errorlevel 1 (
    echo 打包失敗
    pause
    exit /b 1
)
rem 移除用不到的大檔案（影片解碼、版面分析模型）
del /q "發佈\報廢需求單比對\_internal\cv2\opencv_videoio_ffmpeg*.dll" 2>nul
rmdir /s /q "發佈\報廢需求單比對\_internal\pymupdf\layout\resources\onnx" 2>nul
".venv\Scripts\python.exe" 寫入使用說明.py "發佈\報廢需求單比對"
rem 財產系統用的「報廢批次登錄」書籤（只放安裝頁；原始碼、測試頁不放）
mkdir "發佈\報廢需求單比對\報廢登錄書籤" 2>nul
copy /y "報廢登錄書籤\安裝書籤.html" "發佈\報廢需求單比對\報廢登錄書籤\" >nul
echo 壓縮成 zip ...
".venv\Scripts\python.exe" 壓縮發佈檔.py
rmdir /s /q build
echo.
echo 完成：發佈\報廢需求單比對\報廢需求單比對.exe
echo 分享給別人：發佈資料夾裡的 報廢需求單比對_v版本.zip
pause