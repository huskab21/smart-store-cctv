import unittest

import numpy as np

import faces


class FakeDetector:
    """Stands in for cv2.FaceDetectorYN: rows of x, y, w, h, 10 landmark numbers, score."""

    def __init__(self, rows):
        self.rows = np.array([[x, y, w, h, *[0] * 10, score] for x, y, w, h, score in rows], dtype=np.float32)

    def setInputSize(self, _):
        pass

    def detect(self, _):
        return 1, self.rows if len(self.rows) else None


class FakeEmbedder:
    def __init__(self, vector):
        self.vector = np.array(vector, dtype=np.float32)

    def alignCrop(self, image, _):
        return image

    def feature(self, _):
        return self.vector[None]


class FindFaceTest(unittest.TestCase):
    image = np.zeros((200, 100, 3), dtype=np.uint8)

    def test_picks_biggest_confident_face(self):
        rows = [(0, 0, 50, 50, 0.95), (0, 0, 100, 100, 0.95), (0, 0, 100, 200, 0.1)]
        self.assertEqual(list(faces.find_face(FakeDetector(rows), self.image)[2:4]), [100, 100])

    def test_skips_tiny_unsure_or_missing_faces(self):
        self.assertIsNone(faces.find_face(FakeDetector([(0, 0, 10, 10, 0.95)]), self.image))
        self.assertIsNone(faces.find_face(FakeDetector([(0, 0, 100, 100, 0.3)]), self.image))
        self.assertIsNone(faces.find_face(FakeDetector([]), self.image))


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.watch = faces.FaceWatch.__new__(faces.FaceWatch)  # skip model loading
        self.watch.detector = FakeDetector([(0, 0, 100, 100, 0.95)])
        self.watch.names = ["bat", "dorj"]
        self.watch.vectors = np.array([[1, 0], [0, 1]], dtype=np.float32)
        self.watch.threshold = 0.6

    def test_close_face_matches_its_name(self):
        self.watch.embedder = FakeEmbedder([0.1, 0.9])
        name, score = self.watch.match(np.zeros((100, 100, 3), dtype=np.uint8))
        self.assertEqual(name, "dorj")
        self.assertGreater(score, 0.9)

    def test_stranger_does_not_match(self):
        self.watch.embedder = FakeEmbedder([1, 1])  # 0.71 to both
        self.watch.threshold = 0.8
        self.assertIsNone(self.watch.match(np.zeros((100, 100, 3), dtype=np.uint8)))


if __name__ == "__main__":
    unittest.main()
