"""What detect.py drew on each analysed frame (boxes, colours, tags), kept for the monitor's rewind.

recorder.py's buffer is the clean camera picture, as training needs it; camera_monitor.py draws these over it when
the owner rewinds, so the tags and scores of that moment are seen again. One .jsonl file per 10 minutes, named by its
first second; a line is [seconds since 1970, [[x1, y1, x2, y2 (0..1 of the picture), colour, text], ...]].
Frames with nobody in them are not written.
"""

import bisect
import json
from pathlib import Path

FILE_S = 600
KEEP_S = 40 * 60  # a little longer than the recorder's 30 min


def file_of(folder: Path, t: float) -> Path:
    return folder / f"{int(t // FILE_S) * FILE_S}.jsonl"


class BoxWriter:
    def __init__(self, folder: Path):
        self.folder, self.path = folder, None
        folder.mkdir(parents=True, exist_ok=True)

    def add(self, t: float, boxes, colours, texts) -> None:
        """boxes: x1, y1, x2, y2 as shares of the picture, one row a person."""
        path = file_of(self.folder, t)
        if path != self.path:  # a new 10 minutes: drop the files the buffer no longer covers
            self.path = path
            for old in self.folder.glob("*.jsonl"):
                if old.stem.isdigit() and int(old.stem) < t - KEEP_S:
                    old.unlink(missing_ok=True)
        rows = [[*(round(float(v), 4) for v in box), int(colour), text] for box, colour, text in zip(boxes, colours, texts)]
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps([round(t, 2), rows], ensure_ascii=False) + "\n")


class BoxReader:
    def __init__(self, folder: Path):
        self.folder, self.path, self.size, self.times, self.rows = folder, None, -1, [], []

    def at(self, t: float, within: float = 1.0) -> list:
        """The rows drawn last before t, [] when that was over `within` seconds earlier (nobody was there).
        shortcut: looks only in t's own 10 min file, so the first second after a file change shows no boxes."""
        path = file_of(self.folder, t)
        size = path.stat().st_size if path.exists() else 0
        if (path, size) != (self.path, self.size):
            self.path, self.size, self.times, self.rows = path, size, [], []
            if size:
                for line in path.read_text(encoding="utf-8").splitlines():
                    try:
                        at, rows = json.loads(line)
                    except ValueError:  # a line still being written
                        continue
                    self.times.append(at)
                    self.rows.append(rows)
        i = bisect.bisect_right(self.times, t)
        return self.rows[i - 1] if i and t - self.times[i - 1] <= within else []
