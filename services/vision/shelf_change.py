"""A painted shelf part that looks different: most of its pixels changed against the picture it started with.

detect.py asks on every analysed frame; a check runs every CHECK_S seconds. A part with a person in front of it is
skipped and the change must be read twice in a row, so someone walking past is not a changed shelf. When half of the
whole picture changed too it was the light or the camera (night mode, lights off), not the shelf: no report.
After either, the new look is the reference, so one change is one message.
"""

import cv2
import numpy as np

from shelf_check import DEFAULTS, changed_share

WIDTH = 320  # compared on a small grey copy, like shelf_check.py: less camera noise, a few ms a check
CHECK_S = 2.0
CHANGED = 0.8  # owner's rule, 2026-12-19: 80% or more of a painted part changed = tell the shop
# A pixel counts as changed past this many grey levels (shelf_check.py's 30 is for its 10-minute snapshots).
# Measured on the shop's 9 cameras, 2026-12-19: a quiet shelf reads 0-5% changed at 12, and a wholly different
# picture 85-89% (62-73% at 30, so 80% could never be reached there).
CFG = {**DEFAULTS, "pixelDelta": 12}
WHOLE = {"x1": 0, "y1": 0, "x2": 1, "y2": 1}
LIGHT = 0.5  # this much of the whole picture changed: not a shelf. shortcut: a part over half the picture never reports


class ShelfChange:
    def __init__(self, rings: list[list[dict]], changed: float = CHANGED):
        """rings: each painted part's outline as normalised {"x", "y"} corners (the zone file's form)."""
        self.changed = changed
        self.parts = [(ring, {"x1": min(p["x"] for p in ring), "y1": min(p["y"] for p in ring),
                              "x2": max(p["x"] for p in ring), "y2": max(p["y"] for p in ring)}) for ring in rings]
        self.refs: list = [None] * len(rings)
        self.hits = [0] * len(rings)
        self.next_at = 0.0

    def step(self, frame: np.ndarray, t: float, people: np.ndarray) -> list[tuple[int, float]]:
        """people: boxes as normalised x1, y1, x2, y2 rows. Returns (part number from 1, changed share 0..1)
        for each part that changed."""
        if t < self.next_at:
            return []
        self.next_at = t + CHECK_S
        h, w = frame.shape[:2]
        gray = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (WIDTH, max(2, round(WIDTH * h / w))),
                          interpolation=cv2.INTER_AREA)
        out = []
        for i, (ring, r) in enumerate(self.parts):
            if any(b[0] < r["x2"] and b[2] > r["x1"] and b[1] < r["y2"] and b[3] > r["y1"] for b in people):
                self.hits[i] = 0
                continue
            if self.refs[i] is None:
                self.refs[i] = gray
                continue
            # shortcut: the reference is never refreshed, so a slow change of light can add up to a report;
            # refresh it on quiet reads if the shop gets such messages at dusk.
            share = changed_share(self.refs[i], gray, r, CFG, ring)
            self.hits[i] = self.hits[i] + 1 if share >= self.changed else 0
            if self.hits[i] >= 2:
                if changed_share(self.refs[i], gray, WHOLE, CFG) < LIGHT:
                    out.append((i + 1, share))
                self.refs[i], self.hits[i] = gray, 0
        return out
