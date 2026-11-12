@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m makro_studio.main
) else (
    ".venv\Scripts\python.exe" -m makro_studio.main
)
