@echo off
rem Paint the shelf zone of each camera with none yet (draw_zones.py). Add --all to redraw every camera.
cd /d "%~dp0.."
.venv\Scripts\python.exe draw_zones.py %*
pause
