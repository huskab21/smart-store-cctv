@echo off
rem «Тавиур тохируулах» on the desktop: opens the shelf setup page (http://127.0.0.1:8765) in the browser.
rem Close this window when done. shelf.py picks the saved shelves up by itself.
chcp 65001 >nul
cd /d "%~dp0.."
set PY=python\python.exe
if not exist %PY% set PY=.venv\Scripts\python.exe
set PYTHONUTF8=1
set /p CAMERA=<camera.txt
%PY% shelf_setup.py "%CAMERA%"
if errorlevel 1 pause
