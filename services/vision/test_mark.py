"""mark: a theft window in a buffer file becomes a clip plus a labels.csv row that train.py reads.

    python test_mark.py
"""

import csv
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

import mark


class Mark(unittest.TestCase):
    def test_clip_and_row(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            mark.BUFFER, mark.OUT = Path(d) / "buffer", Path(d) / "labeled"
            mark.BUFFER.mkdir()
            writer = cv2.VideoWriter(str(mark.BUFFER / "seg.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
            for _ in range(100):  # 10 s
                writer.write(np.zeros((48, 64, 3), np.uint8))
            writer.release()
            mark.mark("seg.mp4", 6, 7, "pocket", "side view")
            with open(mark.OUT / "labels.csv", newline="", encoding="utf-8") as f:
                (row,) = csv.DictReader(f)
            self.assertEqual(row, {"file": "seg_6-7_pocket.mp4", "start_s": "4.0", "end_s": "5.0", "label": "pocket",
                                   "note": "side view"})  # the clip starts LEAD seconds early, so the window moves with it
            with self.assertRaises(SystemExit):  # train.py would silently skip a label it does not know
                mark.mark("seg.mp4", 6, 7, "hide", "")
            clip = cv2.VideoCapture(str(mark.OUT / row["file"]))
            seconds = clip.get(cv2.CAP_PROP_FRAME_COUNT) / 10
            clip.release()
            self.assertAlmostEqual(seconds, 7, delta=0.5)  # 2..9 s: LEAD before, TAIL after


if __name__ == "__main__":
    unittest.main()
