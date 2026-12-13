@echo off
cd /d "%~dp0"
if exist "MakroStudio.exe" (
    start "" "MakroStudio.exe"
) else if exist "target\release\makro-studio.exe" (
    start "" "target\release\makro-studio.exe"
) else (
    echo MakroStudio.exe tidak ditemukan. Jalankan: cargo build --release
    pause
)
