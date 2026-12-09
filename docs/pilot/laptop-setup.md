# Pilot on the shop's own laptop (Windows)

Most shops have no PC, only a DVR. For the first pilot we run `services/vision` on an old Windows laptop on the
same router as the DVR. Later: a small mini PC instead.

## Before the visit

- Ask: laptop CPU and RAM (8 GB+ is best), Windows version, DVR brand and model, DVR login.
- Copy `services/vision/` (without `.venv`) to a USB stick, plus `services/vision/models/` from the team Mac
  (built by `export_model.py`, not in git).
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
5. Copy the folder to e.g. `C:\smart-store\vision`, and write the working URL as one line in `camera.txt` there.
6. Run `windows\install.bat`. It makes `.venv`, installs the packages, then opens the camera frame:
   click the shelf corners, press Enter. That saves `zone.json`. Run it again any time; delete `zone.json` to redraw.
7. It now runs minimised and starts at every login. Check `logs\detect.log`: lines like
   `{"at": "...", "track": 3, "event": "enter"}` when someone stands at the shelf.

`camera.txt` holds the DVR password: it stays on that laptop and never goes to git or chat.
To stop: close the minimised window; `windows\uninstall.bat` removes it from startup.

## During the pilot

- Each day, note real events (time, what happened) and compare with `logs\detect.log` (`at` is wall time).
- Watch Task Manager: if CPU stays near 100%, lower `--rate` in `windows\run.bat` to 2-3.
