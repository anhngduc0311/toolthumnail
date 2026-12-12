@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Dang khoi dong Video Thumbnail Studio...
python main.py

if errorlevel 1 (
    echo.
    echo Chuong trinh gap loi. Nhan phim bat ky de dong...
    pause >nul
)

