@echo off
rem Keeps detect.py running: when it stops (stream dropped, DVR rebooted, crash) it starts again after 10 s.
cd /d "%~dp0.."
set /p CAMERA=<camera.txt
:loop
echo %date% %time% start>> logs\detect.log
rem shortcut: detect.log is never rotated (~100 KB a day of enter/leave lines); rotate it if it ever grows large.
.venv\Scripts\python.exe detect.py "%CAMERA%" --zone zone.json>> logs\detect.log 2>&1
timeout /t 10 /nobreak >nul
goto loop
