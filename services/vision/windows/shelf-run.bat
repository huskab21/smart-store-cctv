@echo off
rem Keeps shelf.py (empty-shelf alerts) running: when it stops (DVR off, crash, shelves re-saved) it starts again in 10 s.
rem The installer puts this in the Startup folder. Python: the installer's python\, else a developer's .venv.
cd /d "%~dp0.."
set PY=python\python.exe
set PYW=python\pythonw.exe
if not exist %PY% (set PY=.venv\Scripts\python.exe& set PYW=.venv\Scripts\pythonw.exe)
rem Shelf and product names are Mongolian: without UTF-8 Python cannot write them to the log.
set PYTHONUTF8=1
set /p CAMERA=<camera.txt
call windows\telegram-env.bat
if not exist logs mkdir logs
rem Updates from the project's latest GitHub release every 30 min (logs\update.log); updater.py runs one copy only.
start "" %PYW% updater.py --every 1800
:loop
echo %date% %time% start>> logs\shelf.log
rem shortcut: shelf.log is never rotated (~1 line per check, ~150 a day at 10 min); rotate it if it ever grows large.
%PY% shelf.py "%CAMERA%" >> logs\shelf.log 2>&1
timeout /t 10 /nobreak >nul
goto loop
