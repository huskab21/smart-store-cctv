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
call windows\telegram-env.bat
rem A webcam (a bare number) serves one program at a time: the background run pauses while this window is open.
rem This window alerts just the same, and run.bat starts again when it closes. An RTSP camera serves both at once.
set WEBCAM=
echo %CAMERA%| findstr /r "^[0-9][0-9]*$" >nul && set WEBCAM=1
if defined WEBCAM .venv\Scripts\python.exe -c "from pathlib import Path; import updater; updater.stop_detector(Path.cwd(), with_loop=True)"
.venv\Scripts\python.exe detect.py "%CAMERA%" --zone zone.json --show > logs\show.log 2>&1
set FAILED=%errorlevel%
if defined WEBCAM start "" /min "%CD%\windows\run.bat"
if not "%FAILED%"=="0" .venv\Scripts\pythonw.exe -c "import sys, tkinter.messagebox as m; m.showerror('Smart Store Vision', sys.argv[1])" "Камерыг нээж чадсангүй. Камер холбогдсон эсэх, камерын хаяг (camera.txt) зөв эсэхийг шалгана уу. Дэлгэрэнгүй: logs\show.log"
