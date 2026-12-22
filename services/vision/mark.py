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
LABELS = ("pocket", "chest", "bag", "normal", "snatch", "other")  # train.py learns from the first four and skips the rest; snatch = detect.py's SNATCH_S rule, other = a theft hidden elsewhere (see the note)
DEFAULT_LABEL = "pocket"


def list_buffer() -> None:
    files = sorted(BUFFER.glob("*.mp4"))
    if not files:
        print("buffer is empty (recorder not running yet?)")
        return
    print(f"{len(files)} segment(s) in {BUFFER} (newest last):")
    for f in files:
        print(f"  {f.name}  {f.stat().st_size // 1024} KB  {datetime.fromtimestamp(f.stat().st_mtime):%H:%M:%S}")


def tape() -> list[tuple[float, Path]]:
    """The buffer files, oldest first, each with the moment it began (this PC's clock, epoch seconds)."""
    return sorted((datetime.strptime(f.stem, "%Y-%m-%d_%H-%M-%S").timestamp(), f) for f in BUFFER.glob("*.mp4"))


def locate(t: float) -> tuple[str, float]:
    """A moment (epoch seconds) -> (the buffer file holding it, seconds inside that file)."""
    for began, f in reversed(tape()):
        if began <= t:
            return f.name, t - began
    sys.exit("that moment is no longer in the buffer (it keeps the last 2 h)")


def clock_ahead() -> float:
    return float(AHEAD.read_text()) if AHEAD.exists() else 0.0


def from_clock(start: str, end: str) -> tuple[str, float, float]:
    """The clock burned into the picture (HH:MM:SS) -> (buffer file holding that moment, start_s, end_s inside it)."""
    files = tape()
    if not files:
        sys.exit("buffer is empty (recorder not running yet?)")
    day = datetime.fromtimestamp(files[-1][0]).date()  # shortcut: a moment before midnight marked after it is not found
    a, b = (datetime.combine(day, datetime.strptime(t, "%H:%M:%S").time()).timestamp() - clock_ahead() for t in (start, end))
    name, inside = locate(a)
    return name, inside, inside + b - a


class Tape:
    """The buffer played as one recording, for the monitor's rewind: seek to a moment, then step picture by picture.
    The newest file is left out: the recorder is still writing it and it cannot be read until it is closed."""

    def __init__(self):
        self.cap, self.began, self.fps, self.t = None, 0.0, 25.0, 0.0

    def close(self) -> None:
        if self.cap:
            self.cap.release()
        self.cap = None

    def open(self, began: float, path: Path, inside: float):
        self.close()
        self.cap, self.began = cv2.VideoCapture(str(path)), began
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 25.0
        last = max(0.0, self.cap.get(cv2.CAP_PROP_FRAME_COUNT) - 1) / self.fps
        inside = min(max(inside, 0.0), last)
        self.cap.set(cv2.CAP_PROP_POS_MSEC, inside * 1000)
        ok, picture = self.cap.read()
        self.t = began + inside
        return picture if ok else None

    def seek(self, t: float):
        """The picture at t, or the nearest the buffer has; None when the buffer is empty. self.t = where it landed."""
        files = tape()[:-1]
        if not files:
            return None
        began, path = next((f for f in reversed(files) if f[0] <= t), files[0])
        return self.open(began, path, t - began)

    def step(self):
        """The next picture, running into the next file; None at the end of the tape (try again later)."""
        ok, picture = self.cap.read() if self.cap else (False, None)
        if ok:
            self.t += 1 / self.fps
            return picture
        after = [f for f in tape()[:-1] if f[0] > self.began]
        return self.open(*after[0], 0.0) if after else None


def mark(name: str, start_s: float, end_s: float, label: str, note: str) -> None:
    files = sorted(BUFFER.glob("*.mp4"))
    src = BUFFER / name
    if src not in files:
        sys.exit(f"no such buffer file: {src}")
    if label not in LABELS:
        sys.exit(f"label must be one of {LABELS}, not {label!r}")
    if end_s <= start_s:
        sys.exit("end_s must be after start_s")
    clip_name = f"{src.stem}_{int(start_s)}-{int(end_s)}_{label}.mp4"
    i, a, b = files.index(src), start_s - LEAD, end_s + TAIL  # seconds from the start of files[i]

    def length(f: Path) -> float:
        cap = cv2.VideoCapture(str(f))
        seconds = cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 15)
        cap.release()
        return max(seconds, 0.0)  # the file still being written: 0

    while a < 0 and i > 0:  # the lead begins in the file before
        i -= 1
        a, b, start_s, end_s = (v + length(files[i]) for v in (a, b, start_s, end_s))
    a = max(a, 0.0)
    writer, written, fps, at = None, 0, 15.0, 0.0  # at: where the file being read begins, in the same seconds
    for f in files[i:]:  # the files are short (recorder.py), so a theft often runs from one into the next
        total = length(f)
        if a < at + total:
            cap = cv2.VideoCapture(str(f))
            cap.set(cv2.CAP_PROP_POS_MSEC, max(a - at, 0.0) * 1000)
            while at + cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 <= b:
                ok, frame = cap.read()
                if not ok:
                    break
                if writer is None:
                    OUT.mkdir(exist_ok=True)
                    fps = cap.get(cv2.CAP_PROP_FPS) or 15
                    writer = cv2.VideoWriter(str(OUT / clip_name), cv2.VideoWriter_fourcc(*"mp4v"), fps, frame.shape[1::-1])
                writer.write(frame)
                written += 1
            cap.release()
        at += total
        if at > b:
            break
    if not written:
        sys.exit("that moment is not in a closed buffer file yet: the recorder closes one every few seconds, try again")
    writer.release()
    span = round(start_s - a, 1), round(min(end_s - a, written / fps), 1)  # cut short when the end is not recorded yet
    labels = OUT / "labels.csv"
    new = not labels.exists()
    with open(labels, "a", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        if new:
            wr.writerow(["file", "start_s", "end_s", "label", "note"])
        wr.writerow([clip_name, *span, label, note])
    print(f"saved {clip_name} ({written} frames), labelled {label} [{span[0]}..{span[1]}s] -> {labels}")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        list_buffer()
    else:
        if ":" in sys.argv[1]:
            sys.argv[1:3] = from_clock(sys.argv[1], sys.argv[2])
        mark(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]),
             sys.argv[4] if len(sys.argv) > 4 else DEFAULT_LABEL,
             sys.argv[5] if len(sys.argv) > 5 else "")
