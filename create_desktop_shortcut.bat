@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$WshShell = New-Object -ComObject WScript.Shell; ^
    $DesktopPath = [System.Environment]::GetFolderPath([System.Environment+SpecialFolder]::Desktop); ^
    $ShortcutPath = Join-Path $DesktopPath 'Makro Studio.lnk'; ^
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath); ^
    $Shortcut.TargetPath = (Join-Path (Get-Location) '.venv\Scripts\pythonw.exe'); ^
    $Shortcut.Arguments = '-m makro_studio.main'; ^
    $Shortcut.WorkingDirectory = (Get-Location).Path; ^
    $Shortcut.IconLocation = (Join-Path (Get-Location) 'src\makro_studio\assets\app.ico') + ',0'; ^
    $Shortcut.Description = 'Makro Studio — Auto Clicker & Macro Recorder'; ^
    $Shortcut.Save(); ^
    Write-Host 'Shortcut desktop berhasil dibuat: ' $ShortcutPath"
pause
