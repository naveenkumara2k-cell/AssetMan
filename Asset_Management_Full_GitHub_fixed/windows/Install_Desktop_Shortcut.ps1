$ErrorActionPreference = "Stop"
$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$TargetBat = Join-Path $AppDir "Launch_App_Windows.bat"
$WshShell = New-Object -ComObject WScript.Shell

# Desktop Shortcut
$DesktopPath = [Environment]::GetFolderPath("Desktop")
$DesktopLnk = Join-Path $DesktopPath "Asset Management.lnk"
$Shortcut = $WshShell.CreateShortcut($DesktopLnk)
$Shortcut.TargetPath = $TargetBat
$Shortcut.WorkingDirectory = $AppDir
$Shortcut.Description = "IT Hardware Maintenance System (Windows 10/11)"
$Shortcut.IconLocation = (Join-Path $AppDir "app_icon.ico")
$Shortcut.Save()

# Start Menu Shortcut
$StartMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$StartLnk = Join-Path $StartMenuDir "Asset Management.lnk"
$Shortcut2 = $WshShell.CreateShortcut($StartLnk)
$Shortcut2.TargetPath = $TargetBat
$Shortcut2.WorkingDirectory = $AppDir
$Shortcut2.Description = "IT Hardware Maintenance System (Windows 10/11)"
$Shortcut2.IconLocation = (Join-Path $AppDir "app_icon.ico")
$Shortcut2.Save()

Write-Host "Installed Desktop and Start Menu shortcuts for Asset Management!" -ForegroundColor Green
