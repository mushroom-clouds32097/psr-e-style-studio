@echo off
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0run_studio.py"
) else (
    start "" "%~dp0..\Style Creator\.venv\Scripts\pythonw.exe" "%~dp0run_studio.py"
)
