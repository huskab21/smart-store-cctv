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


class LiveCapture:
    """A live stream (RTSP) read in its own thread, keeping only the newest frame.

    A plain VideoCapture hands out frames in order: when the PC analyses slower than the camera sends, frames pile
    up and the analysis falls further behind the shop every second (minutes behind after a while). Here read()
    always returns the newest frame, so a slow PC skips frames but is never late. clock() is the time in seconds
    since the stream opened, for the rules' dwell times (frame index / fps is wrong once frames are skipped).
    """

    def __init__(self, cap):
        import threading

        self.cap = cap
        self.fps = cap.get(cv2.CAP_PROP_FPS) or 25
        self.start = time.monotonic()
        self.on_frame = None  # called with (frame, clock()) for every frame, also those read() skips (clips.py)
        self.cond = threading.Condition()
        self.frame, self.seq, self.taken, self.alive = None, 0, 0, cap.isOpened()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        while self.alive:
            ok, frame = self.cap.read()
            with self.cond:
                if not ok:
                    self.alive = False  # stream dropped: read() says so and run.bat / multi_cam.py restarts
                else:
                    self.frame, self.seq = frame, self.seq + 1
                self.cond.notify_all()
            if ok and self.on_frame:
                self.on_frame(frame, self.clock())

    def isOpened(self) -> bool:  # noqa: N802 - same name as cv2.VideoCapture
        return self.alive

    def read(self, timeout: float = 10) -> tuple[bool, np.ndarray | None]:
        """The newest frame not handed out yet (waits for the next one if this one was)."""
        with self.cond:
            if not self.cond.wait_for(lambda: self.seq > self.taken or not self.alive, timeout):
                return False, None
            if self.seq == self.taken:
                return False, None  # dropped
            self.taken = self.seq
            return True, self.frame

    def grab(self) -> bool:
        return self.alive  # nothing to skip: read() already jumps to the newest frame

    def clock(self) -> float:
        return time.monotonic() - self.start

    def get(self, prop: int) -> float:
        return self.fps if prop == cv2.CAP_PROP_FPS else self.cap.get(prop)

    def release(self) -> None:
        self.alive = False
        self.thread.join(timeout=5)
        self.cap.release()


def is_live(source: str) -> bool:
    """A network stream (the DVR), not a file, webcam or screen."""
    return source.lower().startswith(("rtsp://", "rtsps://", "http://", "https://"))


def open_source(source: str, fisheye: bool = False):
    if source.lower().startswith("screen"):
        cap = ScreenCapture(source)
    elif is_live(source):
        cap = LiveCapture(cv2.VideoCapture(source))  # live: never fall behind the shop
    else:
        cap = cv2.VideoCapture(int(source) if source.isdigit() else source)  # a bare number is a camera index
    if fisheye:
        from fisheye import FisheyeUnwrap

        cap = FisheyeUnwrap(cap)
    return cap
