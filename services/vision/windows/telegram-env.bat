@echo off
rem Reads telegram.txt (line 1 bot token, line 2 chat id) into the variables alerts.py reads. Missing file = Telegram off.
if exist telegram.txt (< telegram.txt (set /p TELEGRAM_BOT_TOKEN=& set /p TELEGRAM_CHAT_ID=))
