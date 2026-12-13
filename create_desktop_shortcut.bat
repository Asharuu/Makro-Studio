@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$WshShell = New-Object -ComObject WScript.Shell; ^
    $DesktopPath = [System.Environment]::GetFolderPath([System.Environment+SpecialFolder]::Desktop); ^
    $ShortcutPath = Join-Path $DesktopPath 'Makro Studio.lnk'; ^
    $ExePath = Join-Path (Get-Location) 'MakroStudio.exe'; ^
    if (-not (Test-Path $ExePath)) { $ExePath = Join-Path (Get-Location) 'target\release\makro-studio.exe' }; ^
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath); ^
    $Shortcut.TargetPath = $ExePath; ^
    $Shortcut.WorkingDirectory = (Get-Location).Path; ^
    $Shortcut.IconLocation = (Join-Path (Get-Location) 'assets\app.ico') + ',0'; ^
    $Shortcut.Description = 'Makro Studio — Auto Clicker & Macro Recorder (Rust)'; ^
    $Shortcut.Save(); ^
    Write-Host 'Shortcut desktop berhasil dibuat: ' $ShortcutPath"
pause
