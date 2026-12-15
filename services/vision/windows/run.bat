@echo off
rem Keeps detect.py running: when it stops (stream dropped, DVR rebooted, crash) it starts again after 10 s.
cd /d "%~dp0.."
set /p CAMERA=<camera.txt
set RATE=5
if exist rate.txt set /p RATE=<rate.txt
call windows\telegram-env.bat
if not exist logs mkdir logs
rem Updates from the project's latest GitHub release every 30 min (logs\update.log); updater.py runs one copy only.
start "" .venv\Scripts\pythonw.exe updater.py --every 1800
:loop
echo %date% %time% start>> logs\detect.log
rem shortcut: detect.log is never rotated (~100 KB a day of enter/leave lines); rotate it if it ever grows large.
.venv\Scripts\python.exe detect.py "%CAMERA%" --zone zone.json --rate %RATE% >> logs\detect.log 2>&1
timeout /t 10 /nobreak >nul
goto loop
