import os
import tempfile
import time
import unittest
from pathlib import Path

import cv2
import numpy as np

from suspect_face import FORGET_S, KEEP, KEEP_DAYS, TILE_PX, SuspectFaces
from test_faces import FakeDetector

FRAME = np.random.default_rng(0).integers(0, 255, (400, 600, 3), dtype=np.uint8)  # sharp texture
BOX = np.array([[100, 50, 300, 390]])
FACE = [(50, 10, 60, 60, 0.95)]  # in the crop of BOX: its centre is at 180, 90 of the frame


def size(jpg: bytes) -> tuple[int, int]:
    return cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR).shape[:2]


class SuspectFacesTest(unittest.TestCase):
    def test_keeps_the_best_faces_of_different_moments(self):
        faces = SuspectFaces(FakeDetector(FACE), Path("none"))
        for t, score in ((0, 10), (0.2, 30), (0.4, 20), (5, 50), (10, 5), (15, 40)):
            faces.keep(1, score, t, FRAME[:50, :50])
        self.assertEqual([f[0] for f in faces.faces[1]], [50, 40, 30])

    def test_photo_shows_faces_side_by_side(self):
        faces = SuspectFaces(FakeDetector(FACE), Path("none"))
        for t in range(KEEP + 2):
            faces.see(FRAME, [7], BOX, t * 2.0)
        jpg, has_face = faces.photo(7)
        self.assertTrue(has_face)
        self.assertEqual(size(jpg), (TILE_PX, TILE_PX * KEEP))

    def test_no_clear_face_gives_the_whole_person(self):
        faces = SuspectFaces(FakeDetector([]), Path("none"))
        faces.see(FRAME, [7], BOX, 0)
        jpg, has_face = faces.photo(7)
        self.assertFalse(has_face)
        self.assertEqual(size(jpg), (340, 200))
        self.assertEqual(faces.photo(8), (b"", False))  # never seen

    def test_face_inside_another_persons_box_is_not_used(self):
        faces = SuspectFaces(FakeDetector(FACE), Path("none"))
        faces.see(FRAME, [7, 8], np.array([[100, 50, 300, 390], [150, 50, 350, 390]]), 0)
        self.assertNotIn(7, faces.faces)

    def test_box_past_the_frame_edge(self):
        faces = SuspectFaces(FakeDetector([(0, 0, 60, 60, 0.95)]), Path("none"))
        faces.see(FRAME, [1, 2], np.array([[-20.0, -10, 100, 300], [700, 10, 800, 90]]), 0)
        self.assertTrue(faces.photo(1)[1])
        self.assertEqual(faces.photo(2), (b"", False))

    def test_people_who_left_are_forgotten(self):
        faces = SuspectFaces(FakeDetector(FACE), Path("none"))
        faces.see(FRAME, [7], BOX, 0)
        faces.see(FRAME, [], np.empty((0, 4)), FORGET_S - 1)
        self.assertTrue(faces.photo(7)[1])
        faces.see(FRAME, [], np.empty((0, 4)), FORGET_S + 1)
        self.assertEqual(faces.photo(7), (b"", False))

    def test_saved_with_a_name_the_monitor_reads_and_old_ones_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, recent = Path(tmp, "ch1-old.jpg"), Path(tmp, "ch1-recent.jpg")
            old.touch(), recent.touch()
            os.utime(old, (time.time() - (KEEP_DAYS + 1) * 86400,) * 2)
            faces = SuspectFaces(FakeDetector(FACE), Path(tmp), "5")
            faces.see(FRAME, [7], BOX, 0)
            self.assertEqual((old.exists(), recent.exists()), (False, True))
            saved = faces.save(7)
            self.assertRegex(saved["photo"], r"^ch5-\d{8}-\d{6}-7-face\.jpg$")
            self.assertTrue((Path(tmp) / saved["photo"]).stat().st_size)
            self.assertEqual(faces.save(99), {})


if __name__ == "__main__":
    unittest.main()
