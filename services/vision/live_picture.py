"""One camera's picture for the monitor, in a memory-mapped file: detect.py writes every frame, camera_monitor.py reads.

A .jpg replaced 20 times a second cost the reader 15 ms to open each time (Windows scans every new file): 9 cameras
= 8 pictures a second on screen at best. A mapped file is opened once and a frame is one memory copy, no JPEG.
Layout: seq, height, width (uint32 each), then height x width x 3 BGR bytes. seq is odd while a frame is being
written and changes with every frame, so the reader never shows half of one.
"""

import mmap
from pathlib import Path

import cv2
import numpy as np

HEAD = 12
MAX_H, MAX_W = 1080, 1920  # every file is this big, so a camera changing resolution never resizes a file the monitor holds


class LiveWriter:
    def __init__(self, path: Path):
        size = HEAD + MAX_H * MAX_W * 3
        if not path.exists() or path.stat().st_size != size:
            with open(path, "wb") as f:
                f.truncate(size)
        with open(path, "r+b") as f:
            self.map = mmap.mmap(f.fileno(), 0)
        self.head = np.frombuffer(self.map, np.uint32, 3)
        self.head[0] += self.head[0] % 2  # a writer killed mid-frame left it odd

    def write(self, view: np.ndarray) -> None:
        if view.shape[0] > MAX_H or view.shape[1] > MAX_W:  # a main stream: no monitor tile is bigger than this
            s = min(MAX_H / view.shape[0], MAX_W / view.shape[1])
            view = cv2.resize(view, (int(view.shape[1] * s), int(view.shape[0] * s)))
        h, w = view.shape[:2]
        self.head[0] += 1
        self.head[1:] = h, w
        np.frombuffer(self.map, np.uint8, h * w * 3, HEAD)[:] = view.reshape(-1)
        self.head[0] += 1


class LiveReader:
    def __init__(self, path: Path):
        self.path, self.map, self.seq = path, None, 0

    def read(self) -> np.ndarray | None:
        """A frame written since the last call (BGR), else None. Frames from before the reader opened do not count."""
        if self.map is None:
            try:
                with open(self.path, "rb") as f:
                    self.map = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            except (OSError, ValueError):  # not there yet, or still empty
                return None
            self.head = np.frombuffer(self.map, np.uint32, 3)
            self.seq = int(self.head[0])
        seq, h, w = (int(v) for v in self.head)
        if seq == self.seq or seq % 2 or h > MAX_H or w > MAX_W:
            return None
        frame = np.frombuffer(self.map, np.uint8, h * w * 3, HEAD).reshape(h, w, 3).copy()
        if int(self.head[0]) != seq:
            return None  # written over while it was copied: the next call gets a whole one
        self.seq = seq
        return frame
