@echo off
rem One-time setup on the shop laptop. Double-click it, or run windows\install.bat. Safe to run again.
cd /d "%~dp0.."

if not "%~1"=="" (
  echo %~1>camera.txt
)

py -3.12 --version >nul 2>&1 || (echo Install Python 3.12 from python.org first, then run this again. & pause & exit /b 1)
if not exist .venv py -3.12 -m venv .venv || (pause & exit /b 1)
.venv\Scripts\python.exe -m pip install -r requirements.txt || (pause & exit /b 1)
if not exist models\rfdetr-nano.xml (echo Copy the models folder from smart-store-data\models to %CD%\models, then run this again. & pause & exit /b 1)
rem The action model is optional: without it only the hand rules run. In a full copy of the repo the demo's model is used.
if not exist models\actions.json if not exist ..\..\landing\demo\action-model.json echo Note: no models\actions.json, so only the hand rules will run. Copy it from smart-store-data\models to add the action model.
if not exist camera.txt (echo Write the camera address as one line in %CD%\camera.txt: the DVR's RTSP URL, or 0 for this PC's own webcam. Then run this again. & pause & exit /b 1)
if not exist logs mkdir logs

set /p CAMERA=<camera.txt
if not exist zone.json .venv\Scripts\python.exe pick_zone.py "%CAMERA%" zone.json || (echo Could not save zone.json. & pause & exit /b 1)

rem Startup folder, not a service: the alert popup needs the logged-in user's desktop.
echo start "" /min "%CD%\windows\run.bat"> "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\smart-store-vision.bat"
echo Done. It starts at every login; starting it now. To see the picture with the labels run windows\show.bat.
start "" /min "%CD%\windows\run.bat"
pause
