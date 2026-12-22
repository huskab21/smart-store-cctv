@echo off
rem Paint the theft-watch shelf zone on camera 1 (brush: left = paint, right = erase). Saved to zone-new.json; Claude swaps it in.
cd /d "%~dp0.."
set /p CAMERA=<camera.txt
.venv\Scripts\python.exe pick_zone.py "%CAMERA%" zone-new.json
if errorlevel 1 pause
