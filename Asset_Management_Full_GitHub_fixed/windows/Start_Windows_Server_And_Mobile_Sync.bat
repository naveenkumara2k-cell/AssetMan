@echo off
title Asset Management - Windows Server and Mobile Sync
cd /d "%~dp0"

:: Test if REAL Python 3 is installed (avoids Microsoft Store stub)
python -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 else 1)" >nul 2>&1
if %errorlevel% equ 0 (
    python "%~dp0server.py"
    pause
    exit /b 0
)

py -3 -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 else 1)" >nul 2>&1
if %errorlevel% equ 0 (
    py -3 "%~dp0server.py"
    pause
    exit /b 0
)

:: No Python installed -> automatically start built-in Windows PowerShell server (no install needed!)
echo Python not found. Starting built-in Windows Server (PowerShell)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0win_server.ps1"
pause
