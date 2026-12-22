"""Add a person to the watchlist from the camera: the clearest face seen in the next seconds -> watchlist/<name>.jpg.

    python watch_add.py <name> <rtsp-url> [seconds, default 40]

The person stands facing the camera. Look at the saved photo: it must be the person meant. detect.py --watchlist
reads the folder when it starts, so restart the detector after adding.
"""

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
import cv2

import faces

name, url = sys.argv[1], sys.argv[2]
seconds = float(sys.argv[3]) if len(sys.argv) > 3 else 40
folder = Path(__file__).parent / "watchlist"
folder.mkdir(exist_ok=True)
detector, _ = faces.load_models()
cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
best, best_score, until, n = None, 0.0, time.time() + seconds, 0
while time.time() < until:
    ok, frame = cap.read()
    if not ok:
        break
    n += 1
    if n % 5:  # every 5th frame: the search on a full picture is slow
        continue
    row = faces.find_face(detector, frame)
    if row is None:
        continue
    x, y, w, h = (int(v) for v in row[:4])
    score = w * h * faces.sharpness(frame[max(y, 0) : y + h, max(x, 0) : x + w])
    if score > best_score:
        best_score = score
        best = frame[max(y - h, 0) : y + 2 * h, max(x - w, 0) : x + 2 * w].copy()  # the face with room round it
cap.release()
if best is None or faces.find_face(detector, best) is None:
    sys.exit("no clear face seen: stand closer, facing the camera")
cv2.imwrite(str(folder / f"{name}.jpg"), best)
print(f"saved {folder / (name + '.jpg')} ({best.shape[1]}x{best.shape[0]})")
