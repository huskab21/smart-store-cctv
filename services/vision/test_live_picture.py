"""live_picture: what the writer puts in, the reader gets out, once, and never half a frame.

    python test_live_picture.py
"""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from live_picture import MAX_H, LiveReader, LiveWriter


class Live(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            path = Path(d) / "ch1.raw"
            reader = LiveReader(path)
            self.assertIsNone(reader.read())  # no file yet
            writer = LiveWriter(path)
            writer.write(np.full((4, 6, 3), 1, np.uint8))
            self.assertIsNone(reader.read())  # opened now: a frame from before does not count as live
            frame = np.arange(4 * 6 * 3, dtype=np.uint8).reshape(4, 6, 3)
            writer.write(frame)
            self.assertTrue(np.array_equal(reader.read(), frame))
            self.assertIsNone(reader.read())  # each frame once
            writer.write(np.zeros((8, 2, 3), np.uint8))  # the camera changed resolution
            self.assertEqual(reader.read().shape, (8, 2, 3))
            writer.head[0] += 1  # mid-write
            self.assertIsNone(reader.read())
            again = LiveWriter(path)  # detect.py restarted after being killed mid-frame, the monitor still holds the file
            again.write(np.zeros((MAX_H * 2, 10, 3), np.uint8))  # too big: scaled to fit
            self.assertEqual(reader.read().shape[0], MAX_H)
            del reader, writer, again  # Windows: the maps must go before the folder can


if __name__ == "__main__":
    unittest.main()
