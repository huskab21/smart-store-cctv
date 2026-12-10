import json
import unittest

import numpy as np

from detect import parse_zone
from measure import suggest_rate
from pick_zone import to_zone
from detector import PERSON_COLUMN, MotionGate, detect_people


class ParseZoneTest(unittest.TestCase):
    def test_scales_to_pixels(self):
        zone = parse_zone('[{"x":0,"y":0},{"x":1,"y":0},{"x":0.5,"y":0.5}]', 640, 480)
        self.assertEqual(zone.tolist(), [[0, 0], [640, 0], [320, 240]])

    def test_rejects_bad_zones(self):
        for text in ('[{"x":0,"y":0},{"x":1,"y":1}]', '[{"x":2,"y":0},{"x":1,"y":0},{"x":0,"y":1}]', '{"x":0}'):
            with self.assertRaises((ValueError, KeyError, TypeError)):
                parse_zone(text, 640, 480)


class SuggestRateTest(unittest.TestCase):
    def test_fits_the_measured_speed_between_1_and_5(self):
        self.assertEqual(suggest_rate(50), 5)  # fast PC: detect.py default
        self.assertEqual(suggest_rate(190), 3)  # Mac M2 speed
        self.assertEqual(suggest_rate(2000), 1)


class PickZoneTest(unittest.TestCase):
    def test_saved_zone_reads_back_as_the_same_pixels(self):
        corners = [(64, 48), (600, 50), (320, 430)]
        text = json.dumps(to_zone(corners, 640, 480))
        self.assertEqual(parse_zone(text, 640, 480).tolist(), [list(c) for c in corners])


class DetectPeopleTest(unittest.TestCase):
    def test_keeps_confident_people_and_scales_boxes(self):
        boxes = np.array([[[0.5, 0.5, 0.2, 0.4], [0.1, 0.1, 0.1, 0.1]]], dtype=np.float32)  # cx, cy, w, h
        logits = np.full((1, 2, 91), -10, dtype=np.float32)
        logits[0, 0, PERSON_COLUMN] = 3  # sigmoid ~0.95: kept
        logits[0, 1, PERSON_COLUMN + 1] = 3  # confident, but not a person: dropped
        fake_model = lambda _: [boxes, logits]
        found = detect_people(fake_model, np.zeros((100, 200, 3), dtype=np.uint8), 0.5)
        self.assertEqual(len(found), 1)
        np.testing.assert_allclose(found.xyxy[0], [80, 30, 120, 70])


class MotionGateTest(unittest.TestCase):
    def test_still_scene_then_movement(self):
        gate = MotionGate()
        still = np.full((360, 640, 3), 120, dtype=np.uint8)
        for _ in range(30):
            gate.moved(still)
        self.assertFalse(gate.moved(still))
        moving = still.copy()
        moving[100:250, 200:350] = 255
        self.assertTrue(gate.moved(moving))


if __name__ == "__main__":
    unittest.main()
