"""Was anything really taken? The rules see a hand over the painted shelf, not the item: a man leaning on the desk
with his hand on it, who then lifts his phone to his chest, read as a theft (school camera, 2026-12-21).

ShelfProof keeps the picture as it was with nobody in front. When a hand "picks", detect.py --verify-shelf keeps the
spot round that hand as it looked before the person came; once the person has stepped away the spot is compared with
how it looks now. Nothing changed = nothing was taken. Measured on the school's camera: with nothing moving, not one
pixel of such a spot differs by more than DIFF over 13 s, and a phone lying on the desk is several hundred pixels.
Pure: no models.
"""

import cv2
import numpy as np

WIDTH = 1280  # the picture is compared at this width, in grey
RADIUS = 0.05  # the spot round the hand, x picture width each way
MARGIN = 0.03  # a person's box is widened by this (x picture size) before it counts as "in front"
DIFF = 25  # grey levels a pixel must differ by
MIN_PIXELS = 40  # this many differing pixels = something was taken (or put down)


class ShelfProof:
    def __init__(self):
        self.clean = self.now = self.free = None

    def see(self, frame: np.ndarray, boxes: np.ndarray) -> None:
        """Every analysed frame; boxes: the people, x1 y1 x2 y2 as shares of the picture."""
        height = round(WIDTH * frame.shape[0] / frame.shape[1])
        grey = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(frame, (WIDTH, height)), cv2.COLOR_BGR2GRAY), (5, 5), 0)
        free = np.ones(grey.shape, bool)
        for x1, y1, x2, y2 in np.asarray(boxes, float).reshape(-1, 4):
            free[max(0, int((y1 - MARGIN) * height)):int((y2 + MARGIN) * height) + 1,
                 max(0, int((x1 - MARGIN) * WIDTH)):int((x2 + MARGIN) * WIDTH) + 1] = False
        if self.clean is None:
            self.clean = grey.copy()
        else:
            self.clean[free] = grey[free]  # behind a person the picture from before they came stays
        self.now, self.free = grey, free

    def before(self, point: tuple[float, float]) -> tuple[tuple[slice, slice], np.ndarray]:
        """The spot round a hand (x, y as shares of the picture) as it was before the person stood there."""
        height, r = self.clean.shape[0], int(RADIUS * WIDTH)
        cx, cy = int(point[0] * WIDTH), int(point[1] * height)
        spot = (slice(max(0, cy - r), cy + r), slice(max(0, cx - r), cx + r))
        return spot, self.clean[spot].astype(np.int16)

    def signs(self, kept: tuple[tuple[slice, slice], np.ndarray]) -> tuple[int, int]:
        """How many of the spot's pixels are lighter / darker now (less the median, as changed())."""
        spot, was = kept
        d = self.now[spot].astype(np.int16) - was
        d = d - int(np.median(d))
        return int((d > DIFF).sum()), int((d < -DIFF).sum())

    def changed(self, kept: tuple[tuple[slice, slice], np.ndarray]) -> bool | None:
        """True: the spot looks different now. False: it is as it was. None: somebody is still in front of it."""
        spot, was = kept
        if not self.free[spot].all():
            return None
        d = self.now[spot].astype(np.int16) - was
        return int((np.abs(d - int(np.median(d))) > DIFF).sum()) >= MIN_PIXELS  # less the median: the light went up or down
