"""Turn a missed theft in the rolling buffer into a labelled training clip.

List the buffer with each file's wall-clock start:
    python mark.py

Mark a theft: open a buffer file in any player, scrub to the theft, read the start/end SECONDS shown by the player,
then:
    python mark.py <buffer-file.mp4> <start_s> <end_s> [pocket|chest|bag|normal] [note]
e.g. python mark.py 2026-12-21_12-27-24.mp4 18 24 pocket "camera 303"

Or by the clock burned into the picture, as seen on the monitor (no file name, no player):
    python mark.py 13:28:41 13:28:44 pocket
If the first picture of a buffer file shows a later time than the file's name, put the difference in seconds in
clock_ahead.txt (the school's camera: 6).

It copies [start-LEAD .. end+TAIL] from that file into labeled/<name>.mp4 and appends a row to labeled/labels.csv
(file,start_s,end_s,label,note) with the theft window marked inside the clip. Point train.py at the labeled/ folder
(on a machine with the training deps) to add these to the model: python train.py --data <path>/labeled
"""

import csv
import sys
from datetime import datetime
from pathlib import Path

import cv2

APP = Path(__file__).resolve().parent
BUFFER = APP / "buffer"
OUT = APP / "labeled"
AHEAD = APP / "clock_ahead.txt"  # seconds the camera's burned-in clock runs ahead of the buffer file names (this PC's clock)
LEAD, TAIL = 4.0, 2.0  # seconds of context kept before/after, so the model sees the shelf->pocket motion
LABELS = ("pocket", "chest", "bag", "normal")  # what train.py learns from; any other label is skipped there
DEFAULT_LABEL = "pocket"


def list_buffer() -> None:
    files = sorted(BUFFER.glob("*.mp4"))
    if not files:
        print("buffer is empty (recorder not running yet?)")
        return
    print(f"{len(files)} segment(s) in {BUFFER} (newest last):")
    for f in files:
        print(f"  {f.name}  {f.stat().st_size // 1024} KB  {datetime.fromtimestamp(f.stat().st_mtime):%H:%M:%S}")


def from_clock(start: str, end: str) -> tuple[str, float, float]:
    """The clock burned into the picture (HH:MM:SS) -> (buffer file holding that moment, start_s, end_s inside it)."""
    ahead = float(AHEAD.read_text()) if AHEAD.exists() else 0.0
    for f in sorted(BUFFER.glob("*.mp4"), reverse=True):  # newest first: the first file that began before the moment
        began = datetime.strptime(f.stem, "%Y-%m-%d_%H-%M-%S")
        a, b = (datetime.combine(began.date(), datetime.strptime(t, "%H:%M:%S").time()) for t in (start, end))
        inside = (a - began).total_seconds() - ahead
        if inside >= 0:
            return f.name, inside, inside + (b - a).total_seconds()
    sys.exit(f"{start} is no longer in the buffer (it keeps the last 30 min)")


def mark(name: str, start_s: float, end_s: float, label: str, note: str) -> None:
    src = BUFFER / name
    if not src.exists():
        sys.exit(f"no such buffer file: {src}")
    if label not in LABELS:
        sys.exit(f"label must be one of {LABELS}, not {label!r}")
    if end_s <= start_s:
        sys.exit("end_s must be after start_s")
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 15
    total = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
    if start_s >= total:  # also the file the recorder is still writing: it has no length until it is closed
        sys.exit(f"{name} does not reach {start_s:.0f} s yet: the recorder closes a file every minute, try again then")
    # shortcut: a theft that runs past the end of its 60 s file is cut there, join two files when that loses real thefts
    end_s = min(end_s, total)
    a, b = max(0.0, start_s - LEAD), min(total, end_s + TAIL)
    OUT.mkdir(exist_ok=True)
    clip_name = f"{src.stem}_{int(start_s)}-{int(end_s)}_{label}.mp4"
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(str(OUT / clip_name), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    cap.set(cv2.CAP_PROP_POS_MSEC, a * 1000)
    written = 0
    while cap.get(cv2.CAP_PROP_POS_MSEC) <= b * 1000:
        ok, frame = cap.read()
        if not ok:
            break
        writer.write(frame)
        written += 1
    writer.release()
    cap.release()
    assert written > 0, "no frames extracted: check the file and the seconds"
    labels = OUT / "labels.csv"
    new = not labels.exists()
    with open(labels, "a", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        if new:
            wr.writerow(["file", "start_s", "end_s", "label", "note"])
        wr.writerow([clip_name, round(start_s - a, 1), round(end_s - a, 1), label, note])
    print(f"saved {clip_name} ({written} frames), labelled {label} [{round(start_s-a,1)}..{round(end_s-a,1)}s] -> {labels}")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        list_buffer()
    else:
        if ":" in sys.argv[1]:
            sys.argv[1:4] = from_clock(sys.argv[1], sys.argv[2])
        mark(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]),
             sys.argv[4] if len(sys.argv) > 4 else DEFAULT_LABEL,
             sys.argv[5] if len(sys.argv) > 5 else "")
