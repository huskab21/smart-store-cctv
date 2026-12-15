@echo off
rem Opens a window with the camera picture, the shelf zone and a label on every person: normal or suspicious
rem (in Mongolian), plus the action model's percent. Press Q in the window to close it.
rem A webcam can be read by one program only: close the minimised run.bat window first.
cd /d "%~dp0.."
if not exist camera.txt (echo Run windows\install.bat first. & pause & exit /b 1)
if not exist zone.json (echo Run windows\install.bat first: it saves zone.json. & pause & exit /b 1)
set /p CAMERA=<camera.txt
.venv\Scripts\python.exe detect.py "%CAMERA%" --zone zone.json --show
pause
