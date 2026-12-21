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

    def test_across_files_and_tape(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            mark.BUFFER, mark.OUT = Path(d) / "buffer", Path(d) / "labeled"
            mark.BUFFER.mkdir()
            names = ("2026-12-21_13-28-25.mp4", "2026-12-21_13-28-30.mp4", "2026-12-21_13-28-35.mp4")
            for n, name in enumerate(names):  # 5 s each, every picture painted with its file's number
                writer = cv2.VideoWriter(str(mark.BUFFER / name), cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
                for _ in range(50):
                    writer.write(np.full((48, 64, 3), 60 * n, np.uint8))
                writer.release()
            mark.mark(names[1], 1, 2, "pocket", "")  # LEAD reaches back into the first file, TAIL stays in the second
            with open(mark.OUT / "labels.csv", newline="", encoding="utf-8") as f:
                (row,) = csv.DictReader(f)
            self.assertEqual((row["start_s"], row["end_s"]), ("4.0", "5.0"))
            clip = cv2.VideoCapture(str(mark.OUT / row["file"]))
            self.assertAlmostEqual(clip.get(cv2.CAP_PROP_FRAME_COUNT) / 10, 7, delta=0.5)
            clip.release()

            tape = mark.Tape()  # the newest file counts as still being written: the tape ends with the second
            began = mark.tape()[0][0]
            self.assertLess(tape.seek(began + 2)[0, 0, 0], 30)
            for _ in range(35):  # 3.5 s on: plays into the second file
                picture = tape.step()
            self.assertGreater(picture[0, 0, 0], 30)
            self.assertAlmostEqual(tape.t, began + 5.5, delta=0.3)
            self.assertEqual(mark.locate(tape.t)[0], names[1])
            tape.seek(began + 999)  # past the end: the last picture there is
            self.assertAlmostEqual(tape.t, began + 10, delta=0.3)
            tape.close()

    def test_screen_clock(self):
        with tempfile.TemporaryDirectory() as d:
            mark.BUFFER, mark.AHEAD = Path(d), Path(d) / "clock_ahead.txt"
            for name in ("2026-12-21_13-27-25.mp4", "2026-12-21_13-28-25.mp4"):
                (mark.BUFFER / name).touch()
            mark.AHEAD.write_text("6")  # the first picture of the 13:28:25 file shows 13:28:31
            self.assertEqual(mark.from_clock("13:28:41", "13:28:44"), ("2026-12-21_13-28-25.mp4", 10.0, 13.0))
            self.assertEqual(mark.from_clock("13:28:30", "13:28:33"), ("2026-12-21_13-27-25.mp4", 59.0, 62.0))
            with self.assertRaises(SystemExit):  # already rolled out of the buffer
                mark.from_clock("13:00:00", "13:00:05")


if __name__ == "__main__":
    unittest.main()
