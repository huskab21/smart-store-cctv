"""screen_source.LiveCapture with a fake camera: a slow reader gets the newest frame, never a backlog.

    python test_live_capture.py
"""

import time
import unittest

import cv2
import numpy as np

from screen_source import LiveCapture


class FakeCamera:
    """25 frames a second, frame n filled with n % 256; ends after `count` frames."""

    def __init__(self, count=1000):
        self.n, self.count = 0, count

    def isOpened(self):  # noqa: N802
        return True

    def read(self):
        time.sleep(0.04)
        self.n += 1
        if self.n > self.count:
            return False, None
        return True, np.full((4, 4, 3), self.n % 256, np.uint8)

    def get(self, prop):
        return 25.0 if prop == cv2.CAP_PROP_FPS else 0.0

    def release(self):
        pass


class Live(unittest.TestCase):
    def test_slow_reader_skips_to_the_newest_frame(self):
        cam = FakeCamera()
        cap = LiveCapture(cam)
        ok, first = cap.read()
        self.assertTrue(ok)
        time.sleep(0.5)  # a slow analysis: ~12 frames arrive meanwhile
        ok, frame = cap.read()
        self.assertTrue(ok)
        self.assertGreaterEqual(int(frame[0, 0, 0]) - int(first[0, 0, 0]), 8)  # jumped ahead, not the next in line
        self.assertLessEqual(abs(int(frame[0, 0, 0]) - cam.n % 256), 2)  # and it is about the camera's current one
        cap.release()

    def test_each_frame_handed_out_once(self):
        cap = LiveCapture(FakeCamera())
        _, a = cap.read()
        _, b = cap.read()  # waits for a new frame instead of returning the same one
        self.assertNotEqual(int(a[0, 0, 0]), int(b[0, 0, 0]))
        cap.release()

    def test_stream_end_is_reported(self):
        cap = LiveCapture(FakeCamera(count=3))
        reads = [cap.read(timeout=2)[0] for _ in range(6)]
        self.assertFalse(reads[-1])
        self.assertFalse(cap.isOpened())
        cap.release()

    def test_clock_runs(self):
        cap = LiveCapture(FakeCamera())
        t0 = cap.clock()
        time.sleep(0.2)
        self.assertGreater(cap.clock() - t0, 0.15)
        cap.release()

    def test_on_frame_sees_every_frame_even_those_the_analysis_skips(self):
        seen = []
        cap = LiveCapture(FakeCamera(count=20))
        cap.on_frame = lambda frame, t: seen.append((int(frame[0, 0, 0]), t))
        cap.thread.join(timeout=5)
        self.assertGreaterEqual(len(seen), 18)  # nobody called read()
        self.assertEqual([n for n, _ in seen], sorted(n for n, _ in seen))
        self.assertGreater(seen[-1][1], seen[0][1])
        cap.release()


if __name__ == "__main__":
    unittest.main()
