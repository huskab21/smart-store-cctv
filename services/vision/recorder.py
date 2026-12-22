"""Rolling buffer of a camera: 10 s mp4 segments in buffer/, only the last ROLL_MIN minutes kept (older auto-deleted).

    python recorder.py <rtsp-url>

So a missed theft can be rewound: each file is named by its wall-clock start (YYYY-MM-DD_HH-MM-SS.mp4) and the
camera's own clock is burned into the picture, so the exact second is read off the frame. The segment to open is the
one whose start time is just before that second; the offset inside it is (second - file start). Feed that clip and a
labels.csv row to train.py to improve the model.

shortcut: re-encodes with OpenCV (mp4v) because no ffmpeg CLI is installed; light on the Low stream (704x576).
Upgrade to `ffmpeg -c copy` (zero CPU, full quality) once ffmpeg is available.
"""

import os
import sys
import time
from datetime import datetime
from pathlib import Path

os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp|stimeout;10000000"
import cv2

URL = sys.argv[1]
SEG_S = 10  # a file can be read only once it is closed: the monitor's rewind reaches to the last closed one
ROLL_MIN = 120  # 2 h (~1.2 GB): the owner often reports a wrong alert more than 30 min later (2026-12-22)
BUFFER = Path(__file__).resolve().parent / "buffer"
BUFFER.mkdir(exist_ok=True)


def purge() -> None:
    cutoff = time.time() - (ROLL_MIN + 1) * 60
    for f in BUFFER.glob("*.mp4"):
        if f.stat().st_mtime < cutoff:
            try:
                f.unlink()
            except OSError:
                pass


def open_cap():
    cap = cv2.VideoCapture(URL, cv2.CAP_FFMPEG)
    fps = cap.get(cv2.CAP_PROP_FPS)
    return cap, (fps if 1 <= fps <= 60 else 15)


while True:
    cap, fps = open_cap()
    if not cap.isOpened():
        time.sleep(5)
        continue
    writer, seg_start = None, 0.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break  # stream dropped: reopen
            now = time.time()
            if writer is None or now - seg_start >= SEG_S:
                if writer:
                    writer.release()
                purge()
                name = datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".mp4"
                h, w = frame.shape[:2]
                writer = cv2.VideoWriter(str(BUFFER / name), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                seg_start = now
            writer.write(frame)
    finally:
        if writer:
            writer.release()
        cap.release()
    time.sleep(3)
