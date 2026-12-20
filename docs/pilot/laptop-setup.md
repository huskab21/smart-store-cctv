# Pilot on the shop's own laptop (Windows)

**Empty-shelf alerts (the first feature):** run `Smart-Store-Vision-Setup.exe` from the USB stick (CI artifact of
the «Build Windows installer» workflow). No Python install. Enter the DVR address (or `0`) and, if you have them,
the Telegram bot token and chat id. Then «Тавиураа одоо зурах» opens the setup page: draw round each shelf, name
it, «Хадгалах». It runs at every login; the log is `logs\shelf.log`. To redraw, the desktop icon «Тавиур тохируулах».

The rest of this page is the older theft-detection pilot (`windows\install.bat`, Python 3.12 + `.venv`).

Most shops have no PC, only a DVR. For the first pilot we run `services/vision` on an old Windows laptop on the
same router as the DVR. Later: a small mini PC instead.

## Before the visit

- Ask: laptop CPU and RAM (8 GB+ is best), Windows version, DVR brand and model, DVR login.
- Copy `services/vision/` (without `.venv`) to a USB stick, plus `services/vision/models/` from the team Mac
  (built by `export_model.py`, not in git).
- For a one-click Windows install, run `windows\build-installer.ps1` on Windows. It creates
  `dist\Smart-Store-Vision-Setup.exe`. Copy that EXE to the USB stick instead of copying the whole source folder.
- The action model needs no copying for a first run: with no `models\actions.json` the service loads the public
  model that comes with the repo (`landing/demo/action-model.json`). A model trained on more footage
  (`data/models/actions.json` from `train.py`) goes into that `models/` folder as `actions.json`.
- Download the Python 3.12 Windows installer from python.org.

## At the shop

1. **Laptop power**: Settings → Power: on charger never sleep; lid close: do nothing. Keep it plugged in.
2. **Network**: connect the laptop to the DVR's router, by cable if possible.
3. **Test the stream in VLC** (Media → Open Network Stream). Use the substream, it is lighter. Common forms:
   - Hikvision: `rtsp://USER:PASS@DVR_IP:554/Streaming/Channels/102` (camera 1; camera 2 is `202`)
   - Dahua: `rtsp://USER:PASS@DVR_IP:554/cam/realmonitor?channel=1&subtype=1`
   - XMeye / cheap DVRs: `rtsp://DVR_IP:554/user=USER&password=PASS&channel=1&stream=1.sdp`
   If none works, check the DVR menu: RTSP may need to be switched on.
4. **Install Python 3.12** (default options).
5. For a source copy, copy the folder to e.g. `C:\smart-store\vision`, and write the working URL as one line
   in `camera.txt` there. For the EXE installer, run `Smart-Store-Vision-Setup.exe` and enter the RTSP URL on
   the setup page. (To try it with no DVR, enter `0`: the laptop's own webcam.)
6. The installer or `windows\install.bat` makes `.venv`, installs the packages, then opens the camera frame:
   hold the left button and paint over the shelves (right button erases, wheel = brush size), press Enter. That saves `zone.json`. Run it again any time; delete `zone.json` to redraw.
7. It now runs minimised and starts at every login. Check `logs\detect.log`: lines like
   `{"at": "...", "track": 3, "event": "enter"}` when someone stands at the shelf, and a first line
   `action model: ...action-model.json (alert at 0.83 x 3 windows)` when the action model is in use.
8. To look at what it sees, run `windows\show.bat`: the camera picture with the shelf zone and a label on every
   person, «Хэвийн» (green) or «Сэжигтэй» (red) with the model's percent. Q closes the window.

`camera.txt` holds the DVR password: it stays on that laptop and never goes to git or chat.
To stop: close the minimised window; `windows\uninstall.bat` removes it from startup.

## During the pilot

- Each day, note real events (time, what happened) and compare with `logs\detect.log` (`at` is wall time).
- Watch Task Manager: if CPU stays near 100%, lower `--rate` in `windows\run.bat` to 2-3. If it is still too
  much with several people at the shelf, add `--pose-rate 5` (fewer poses for the action model, some thefts missed).
- Model alerts are lines with `"event": "model:pocket"` (or `model:bag`, `model:chest`, `model:hide`) and a Telegram
  message «AI загвар: бараагаа ... хийсэн байж магадгүй». `--no-actions` in `run.bat` switches the model off.
