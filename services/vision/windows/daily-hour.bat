@echo off
rem One busy evening hour of camera 1 to Supabase (daily_hour.py). Task Scheduler runs it at 20:40 and at log-in;
rem add both once (docs/supabase-setup.md):
rem   schtasks /create /tn "Smart Store hour" /sc daily /st 20:40 /tr "\"%CD%\windows\daily-hour.bat\""
rem   schtasks /create /tn "Smart Store hour login" /sc onlogon /delay 0005:00 /tr "\"%CD%\windows\daily-hour.bat\""
cd /d "%~dp0.."
if not exist logs mkdir logs
.venv\Scripts\python.exe daily_hour.py >> logs\daily_hour.log 2>&1
