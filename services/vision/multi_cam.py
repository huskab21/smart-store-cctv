"""Theft watch on several DVR channels: one detect.py per camera, each restarted 10 s after it stops.

    python multi_cam.py            # channels from cameras.txt, zones from zones/ch<N>.json

camera.txt holds one channel's RTSP URL (channel=N in it); each channel's URL is that one with N replaced.
cameras.txt: the channels, e.g. "1,2,4,5". A channel starts once zones/ch<N>.json exists (draw_zones.py
draws them); a new zone file is picked up within 30 s and a re-saved one restarts that camera.
Logs: logs/detect-ch<N>.log (every event line carries "cam": "<N>").

Sized for a weak PC: the analysed rate per camera (rate.txt, default 0.5 frames/s) and one model thread each.
main.txt: channels read from the DVR's main stream (subtype=0), e.g. "2,7". On a sub stream a person far from the
camera is 50-80 px tall and the pose reader finds them in 7-35% of pictures (measured 2026-12-19; 60-64% on the
main stream), so hands at the shelf go unseen. It costs decoding a 2-8 MP stream: only for cameras that need it.
face_photo.txt: while it exists theft alerts carry the person's clearest face pictures (detect.py --face-photo).
threshold.txt: the points that count as theft, e.g. 13 (default: score.py's 10).
A PC with a graphics card: device.txt holding DML or DML:1 (detector.py) and a higher rate.txt.
detect.py skips the model on a still picture, so a camera nobody walks past costs little.
"""

import re
import subprocess
import sys
import time
from pathlib import Path

from score import ALERT_THRESHOLD

APP = Path(__file__).resolve().parent
ZONES = APP / "zones"
LOGS = APP / "logs"
LIVE = APP / "live"  # ch<N>.raw: each camera's picture with boxes and labels (live_picture.py, camera_monitor.py)
RESTART_S = 10
SCAN_S = 30


def channel_url(base: str, channel: int) -> str:
    if not re.search(r"channel=\d+", base):
        if channel == 1:
            return base  # one camera with its own address (UniFi, webcam): it is channel 1
        raise ValueError("camera.txt has no channel=N to replace (Dahua: .../cam/realmonitor?channel=1&subtype=1)")
    return re.sub(r"channel=\d+", f"channel={channel}", base)


def read_channels(path: Path) -> list[int]:
    return [int(c) for c in re.findall(r"\d+", path.read_text(encoding="utf-8"))] if path.exists() else []


def read_rate(path: Path, default: float = 0.5) -> float:
    try:
        return float(path.read_text(encoding="utf-8-sig").strip())  # Notepad's UTF-8 has a BOM
    except (OSError, ValueError):
        return default


def alerts_off() -> bool:
    """alerts_off.txt next to this file: thefts are logged and shown in camera_monitor.py, but no popup / Telegram."""
    return (APP / "alerts_off.txt").exists()


def face_photo() -> bool:
    """face_photo.txt next to this file: the owner agreed in writing that faces go to their Telegram with an alert."""
    return (APP / "face_photo.txt").exists()


def command(base: str, channel: int, rate: float, pose_rate: float = 10, quiet: bool = False, device: str = "CPU",
            threshold: int = ALERT_THRESHOLD, main: bool = False, threads: int = 1, faces: bool = False) -> list[str]:
    # pose_rate: the action model learnt from 10 poses a second; fewer and a quick hiding move falls between them.
    # Poses are read only for people at a shelf, in their last box, so they cost far less than the detector.
    url = channel_url(base, channel)
    return [sys.executable, str(APP / "detect.py"), url.replace("subtype=1", "subtype=0") if main else url, "--zone", str(ZONES / f"ch{channel}.json"),
            "--rate", str(rate), "--threads", str(threads), "--device", device, "--pose-rate", str(pose_rate), "--camera", str(channel),
            "--live", str(LIVE / f"ch{channel}.raw"), "--threshold", str(threshold)] + (["--no-alerts"] if quiet else []) + (["--face-photo"] if faces else [])


def main() -> int:
    base = (APP / "camera.txt").read_text(encoding="utf-8").strip()
    LOGS.mkdir(exist_ok=True)
    ZONES.mkdir(exist_ok=True)
    LIVE.mkdir(exist_ok=True)
    running: dict[int, tuple[subprocess.Popen, tuple, object]] = {}  # channel -> (process, (zone mtime, threshold, main stream, face photo), log file)
    stopped_at: dict[int, float] = {}
    while True:
        channels = read_channels(APP / "cameras.txt")
        rate = read_rate(APP / "rate.txt")
        pose_rate = read_rate(APP / "pose_rate.txt", 10)
        threshold = round(read_rate(APP / "threshold.txt", ALERT_THRESHOLD))
        main = read_channels(APP / "main.txt")
        # threads.txt: model threads per camera. One thread takes 325 ms a frame (Ryzen 9 7940HS, 2026-12-22): the boxes
        # trail the people at any rate.txt above 2. Four take 113 ms; only for a PC with cores to spare.
        threads = round(read_rate(APP / "threads.txt", 1))
        device = (APP / "device.txt").read_text(encoding="utf-8").strip() if (APP / "device.txt").exists() else "CPU"
        faces = face_photo()
        for ch in channels:
            zone = ZONES / f"ch{ch}.json"
            proc = running.get(ch)
            if proc and proc[0].poll() is None and zone.exists() and (zone.stat().st_mtime, threshold, ch in main, faces) == proc[1]:
                continue  # running on its current zone, threshold, stream and face photo switch
            if proc and proc[0].poll() is None:  # zone re-saved or deleted, threshold.txt, main.txt or face_photo.txt changed: restart on the new one
                proc[0].kill()
                proc[0].wait()
            if proc:
                proc[2].close()
                running.pop(ch)
                stopped_at.setdefault(ch, time.time())
            if not zone.exists() or time.time() - stopped_at.get(ch, 0) < RESTART_S:
                continue
            log = open(LOGS / f"detect-ch{ch}.log", "a", encoding="utf-8")
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} start camera {ch}\n")
            log.flush()
            p = subprocess.Popen(command(base, ch, rate, pose_rate, alerts_off(), device, threshold, ch in main, threads, faces), cwd=APP, stdout=log, stderr=log,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            running[ch] = (p, (zone.stat().st_mtime, threshold, ch in main, faces), log)
            stopped_at.pop(ch, None)
            print(f"{time.strftime('%H:%M:%S')} camera {ch} started (pid {p.pid})", flush=True)
        for ch in [c for c in running if c not in channels]:  # taken out of cameras.txt
            p, _, log = running.pop(ch)
            p.kill()
            log.close()
            print(f"{time.strftime('%H:%M:%S')} camera {ch} stopped (not in cameras.txt)", flush=True)
        time.sleep(SCAN_S if all(c in running for c in channels) else RESTART_S)


if __name__ == "__main__":
    sys.exit(main())
