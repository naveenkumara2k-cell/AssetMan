@echo off
title Build Standalone Windows EXE - IT Hardware Ops
cd /d "%~dp0"
echo Installing PyInstaller (requires internet once)...
python -m pip install --upgrade pyinstaller
if %errorlevel% neq 0 (
    echo Failed to install PyInstaller. Make sure Python 3 is installed.
    pause
    exit /b 1
)
echo Building Asset_Management.exe...
pyinstaller --onefile --name "Asset_Management" --icon=app_icon.ico --add-data "index.html;." --add-data "manifest.json;." --add-data "sw.js;." --add-data "app_icon_192.png;." --add-data "app_icon_512.png;." --add-data "app_icon.ico;." server.py
echo.
echo Done! Your standalone EXE is inside the "dist" folder: dist\Asset_Management.exe
pause
