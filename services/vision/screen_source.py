"""Read a part of the screen as if it were a camera, for detect.py / pick_zone.py.

For cameras we can only watch in a browser (for example a UniFi Stream Sharing link at monitor.ui.com).
Source strings:
  screen          the whole main screen
  screen:left     the left half   (put the browser there with Win + Left arrow)
  screen:right    the right half
  screen:X,Y,W,H  a rectangle in screen pixels
  0, 1, ...       this PC's own camera (webcam), to try things out without a DVR
Anything else goes to cv2.VideoCapture as before (rtsp://..., a video file).

Needs: .venv\\Scripts\\pip install mss
"""

import time

import cv2
import numpy as np

FPS = 10.0  # screen grabs per second, the same pace the action model was trained on


class ScreenCapture:
    def __init__(self, spec: str, fps: float = FPS):
        import mss  # only needed for screen sources

        self.sct = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
        screen = self.sct.monitors[1]  # [0] is all screens together, [1] the main one
        x, y, w, h = screen["left"], screen["top"], screen["width"], screen["height"]
        part = spec.partition(":")[2].strip().lower()
        if part == "left":
            w //= 2
        elif part == "right":
            x, w = x + w // 2, w - w // 2
        elif part:
            x, y, w, h = (int(v) for v in part.split(","))
        if w < 32 or h < 32:
            raise ValueError(f"screen area too small: {spec}")
        self.area = {"left": x, "top": y, "width": w, "height": h}
        self.fps = fps
        self.next_at = time.monotonic()

    def isOpened(self) -> bool:  # noqa: N802 - same name as cv2.VideoCapture
        return True

    def read(self) -> tuple[bool, np.ndarray | None]:
        # Keep a steady pace so frame index / fps stays close to the real clock.
        wait = self.next_at - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.next_at = max(self.next_at, time.monotonic() - 1 / self.fps) + 1 / self.fps
        try:
            shot = np.asarray(self.sct.grab(self.area))
        except Exception:  # screen locked, display changed
            return False, None
        return True, cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)

    def grab(self) -> bool:
        # detect.py skips frames with grab() when --rate < fps: skip a time slot so the clock stays right.
        self.next_at += 1 / self.fps
        return True

    def get(self, prop: int) -> float:
        if prop == cv2.CAP_PROP_FPS:
            return self.fps
        return 0.0

    def release(self) -> None:
        self.sct.close()


def open_source(source: str, fisheye: bool = False):
    if source.lower().startswith("screen"):
        cap = ScreenCapture(source)
    else:
        cap = cv2.VideoCapture(int(source) if source.isdigit() else source)  # a bare number is a camera index
    if fisheye:
        from fisheye import FisheyeUnwrap

        cap = FisheyeUnwrap(cap)
    return cap
