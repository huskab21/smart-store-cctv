import unittest

import numpy as np

import faces


def fake_detector(rows):
    return lambda _: [np.array(rows, dtype=np.float32).reshape(1, 1, -1, 7)]


class FindFaceTest(unittest.TestCase):
    image = np.zeros((200, 100, 3), dtype=np.uint8)

    def test_picks_biggest_confident_face(self):
        rows = [[0, 1, 0.95, 0.0, 0.0, 0.5, 0.25], [0, 1, 0.95, 0.0, 0.0, 1.0, 0.5], [0, 1, 0.1, 0, 0, 1, 1]]
        self.assertEqual(faces.find_face(fake_detector(rows), self.image).shape[:2], (100, 100))

    def test_skips_tiny_or_unsure_faces(self):
        self.assertIsNone(faces.find_face(fake_detector([[0, 1, 0.95, 0, 0, 0.1, 0.1]]), self.image))
        self.assertIsNone(faces.find_face(fake_detector([[0, 1, 0.3, 0, 0, 1, 1]]), self.image))


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.watch = faces.FaceWatch.__new__(faces.FaceWatch)  # skip model loading
        self.watch.detector = fake_detector([[0, 1, 0.95, 0, 0, 1, 1]])
        self.watch.names = ["bat", "dorj"]
        self.watch.vectors = np.array([[1, 0], [0, 1]], dtype=np.float32)
        self.watch.threshold = 0.6

    def test_close_face_matches_its_name(self):
        self.watch.embedder = lambda _: [np.array([0.1, 0.9], dtype=np.float32)]
        name, score = self.watch.match(np.zeros((100, 100, 3), dtype=np.uint8))
        self.assertEqual(name, "dorj")
        self.assertGreater(score, 0.9)

    def test_stranger_does_not_match(self):
        self.watch.embedder = lambda _: [np.array([1, 1], dtype=np.float32)]  # 0.71 to both
        self.watch.threshold = 0.8
        self.assertIsNone(self.watch.match(np.zeros((100, 100, 3), dtype=np.uint8)))


if __name__ == "__main__":
    unittest.main()
