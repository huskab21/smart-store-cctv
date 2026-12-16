@echo off
rem ????????? ???????: every watched camera with the theft watch's boxes, labels and theft list.
cd /d "%~dp0.."
start "" .venv\Scripts\pythonw.exe camera_monitor.py
