@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Dang dong goi VideoThumbnailStudio.exe (1 file doc lap)...
python -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "VideoThumbnailStudio" ^
    --collect-data customtkinter ^
    --exclude-module torch ^
    --exclude-module torchaudio ^
    --exclude-module scipy ^
    --exclude-module sklearn ^
    --exclude-module librosa ^
    --exclude-module numba ^
    --exclude-module llvmlite ^
    --exclude-module onnxruntime ^
    --exclude-module whisper ^
    --exclude-module sympy ^
    --exclude-module yt_dlp ^
    --exclude-module matplotlib ^
    --exclude-module pandas ^
    --exclude-module pytest ^
    main.py

if errorlevel 1 (
    echo.
    echo Dong goi THAT BAI! Kiem tra loi o tren.
    pause
    exit /b 1
)

echo.
echo ======================================================
echo THANH CONG! File EXE da duoc tao tai:
echo %~dp0dist\VideoThumbnailStudio.exe
echo ======================================================
pause

