@echo off
rem One-click check on the shop PC: how fast it analyses the camera, and whether Telegram works.
cd /d "%~dp0.."
if not exist camera.txt (echo Run windows\install.bat first. & pause & exit /b 1)
set /p CAMERA=<camera.txt
call windows\telegram-env.bat

echo Measuring the camera for 30 seconds...
.venv\Scripts\python.exe measure.py "%CAMERA%" --seconds 30
echo If ms/frame p95 is over 200, put the suggested --rate number in rate.txt next to camera.txt.

if not defined TELEGRAM_CHAT_ID (echo Telegram is off: write the bot token and the chat id in %CD%\telegram.txt, one per line. & pause & exit /b 0)
.venv\Scripts\python.exe -c "import alerts; alerts.notify('Smart store: test message')"
echo A red window should open now, and the test message should reach Telegram. No message: check telegram.txt.
pause
