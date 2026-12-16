@echo off
rem Theft watch on every camera in cameras.txt (multi_cam.py). Starts at login from the Startup folder.
cd /d "%~dp0.."
call windows\telegram-env.bat
if not exist logs mkdir logs
start "" .venv\Scripts\pythonw.exe updater.py --every 1800
:loop
.venv\Scripts\python.exe multi_cam.py >> logs\multi_cam.log 2>&1
timeout /t 10 /nobreak >nul
goto loop
