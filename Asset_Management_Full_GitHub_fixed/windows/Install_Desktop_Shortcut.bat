@echo off
title Asset Management - Install Desktop Shortcut
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install_Desktop_Shortcut.ps1"
echo.
echo Desktop and Start Menu shortcuts created! You can now launch "Asset Management" from your Desktop or Start Menu.
pause
