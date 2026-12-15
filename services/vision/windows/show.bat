@echo off
rem Opens a window with the camera picture, the shelf zone and a label on every person: normal or suspicious
rem (in Mongolian), plus the action model's percent. Press Q or the window's X to close it.
rem The model libraries' warnings go to logs\show.log, not to this window; an error shows as a message box.
rem UTF-8 so the Mongolian message below reaches Python intact; this file is saved as UTF-8 without BOM.
chcp 65001 >nul
cd /d "%~dp0.."
if not exist camera.txt (echo Run windows\install.bat first. & pause & exit /b 1)
if not exist zone.json (echo Run windows\install.bat first: it saves zone.json. & pause & exit /b 1)
if not exist logs mkdir logs
set /p CAMERA=<camera.txt
set GLOG_minloglevel=2
set TF_CPP_MIN_LOG_LEVEL=3
.venv\Scripts\python.exe detect.py "%CAMERA%" --zone zone.json --show > logs\show.log 2>&1
if errorlevel 1 .venv\Scripts\pythonw.exe -c "import sys, tkinter.messagebox as m; m.showerror('Smart Store Vision', sys.argv[1])" "Камерыг нээж чадсангүй. Камерын хаяг (camera.txt) зөв эсэх, эсвэл арын хяналт (run.bat) вебкамерыг ашиглаж байгаа эсэхийг шалгана уу. Дэлгэрэнгүй: logs\show.log"
