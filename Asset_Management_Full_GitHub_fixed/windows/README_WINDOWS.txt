============================================================
ASSET MANAGEMENT — WINDOWS 10 & WINDOWS 11 SETUP GUIDE
============================================================

1. INSTANT WINDOWS APP (No installation needed — works on ALL Windows 10 & 11 PCs)
   - Extract this ZIP folder anywhere on your PC (e.g., C:\Asset_Management\).
   - Double-click "Launch_App_Windows.bat".
   - The app opens in a clean standalone Windows desktop window (using built-in Microsoft Edge).
   - Optional: Double-click "Install_Desktop_Shortcut.bat" to add an "Asset Management" icon to your Windows Desktop and Start Menu.

2. LIVE WINDOWS SQLITE DATABASE + MOBILE WI-FI SYNC (Recommended for PC + Mobile)
   - Make sure Python 3 is installed on Windows.
   - Double-click "Start_Windows_Server_And_Mobile_Sync.bat".
   - All your assets, service calls, and call transfers are saved in "it_hardware_data.db" (SQLite) on your PC.
   - Open the Mobile Wi-Fi URL shown in the console (e.g., http://192.168.1.x:8765) on your phone browser (same Wi-Fi) — both Windows PC and Mobile stay synced automatically!

3. BUILD A SINGLE .EXE FILE (Optional)
   - Double-click "Build_Windows_EXE.bat" on Windows to generate "dist\Asset_Management.exe".

WINDOWS KEYBOARD SHORTCUTS:
   - Ctrl + K  : Quick Search (Assets / Calls)
   - Alt + A   : Add New Hardware Asset
   - Alt + N   : Log New Service Call
   - Esc       : Close open dialog
