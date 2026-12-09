@echo off
rem Stops starting at login. Close the minimised run.bat window to stop it now.
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\smart-store-vision.bat" 2>nul
echo Removed from startup.
pause
