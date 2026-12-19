import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
import supervision as sv

from detect import between_frames, model_text, parse_zone
from labels import annotators, person_label
from measure import suggest_rate
from web_clip import convert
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

    def test_box_dragged_past_the_edge_is_saved_inside_the_picture(self):
        text = json.dumps(to_zone([(-30, 48), (700, 50), (320, 500)], 640, 480))
        self.assertEqual(parse_zone(text, 640, 480).tolist(), [[0, 48], [640, 50], [320, 480]])


class BetweenFramesTest(unittest.TestCase):
    def test_about_ten_poses_a_second_at_any_frame_rate(self):
        self.assertEqual(between_frames(6, 30, 10), {3})  # 30 fps, analysed 5 times a second: one more pose halfway
        self.assertEqual(between_frames(5, 25, 10), {2})
        self.assertEqual(between_frames(15, 30, 10), {3, 6, 9, 12})  # --rate 2
        self.assertEqual(between_frames(2, 10, 10), {1})

    def test_no_extra_poses_when_the_camera_is_slow_or_the_model_wants_none(self):
        self.assertEqual(between_frames(1, 5, 10), set())
        self.assertEqual(between_frames(6, 30, 5), set())
        self.assertEqual(between_frames(6, 30, 0), set())


class ModelTextTest(unittest.TestCase):
    def test_names_the_place_when_a_hand_was_seen_there(self):
        self.assertEqual(model_text("pocket", 0.87, 3), "AI загвар: бараагаа халаасандаа хийсэн байж магадгүй (87%, #3)")

    def test_says_hidden_when_the_place_is_unknown(self):
        self.assertEqual(model_text(None, 0.9, 1), "AI загвар: бараагаа нуусан байж магадгүй (90%, #1)")


class PersonLabelTest(unittest.TestCase):
    def test_same_words_as_the_browser_demo(self):
        self.assertEqual(person_label(3, False, None), "#3 Хэвийн")
        self.assertEqual(person_label(3, True, 0.87), "#3 Сэжигтэй · AI 87%")

    def test_plain_letters_when_no_font_can_draw_cyrillic(self):
        self.assertEqual(person_label(3, False, None, cyrillic=False), "#3 normal")
        self.assertEqual(person_label(3, True, 0.87, cyrillic=False), "#3 SUSPICIOUS AI 87%")

    def test_normal_is_drawn_green_and_suspicious_red(self):
        boxes, labels, cyrillic = annotators()
        people = sv.Detections(xyxy=np.array([[20, 60, 80, 150], [120, 60, 180, 150]], dtype=np.float32),
                               tracker_id=np.array([1, 2]))
        colours = np.array([0, 1])
        view = boxes.annotate(np.zeros((160, 200, 3), dtype=np.uint8), people, custom_color_lookup=colours)
        texts = [person_label(1, False, None, cyrillic), person_label(2, True, 0.9, cyrillic)]
        view = labels.annotate(view, people, texts, custom_color_lookup=colours)
        blue, green, red = (int(v) for v in view[100, 20])  # left edge of the first box (OpenCV keeps BGR)
        self.assertTrue(green > red and green > blue)
        blue, green, red = (int(v) for v in view[100, 120])
        self.assertTrue(red > green and red > blue)
        self.assertGreater(int(view[:58].sum()), 0)  # the labels were drawn above the boxes


class WebClipTest(unittest.TestCase):
    def test_a_clip_browsers_refuse_becomes_webm_with_the_same_frames(self):
        with tempfile.TemporaryDirectory() as folder:
            clip, out = Path(folder) / "clip.mp4", Path(folder) / "clip.webm"
            writer = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
            for shade in range(12):
                writer.write(np.full((48, 64, 3), shade * 20, dtype=np.uint8))
            writer.release()
            frames = convert(clip, out)
            if not frames:
                self.skipTest("this OpenCV build cannot write VP8")
            self.assertEqual(frames, 12)
            video = cv2.VideoCapture(str(out))
            self.assertEqual((int(video.get(cv2.CAP_PROP_FRAME_WIDTH)), int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))), (64, 48))
            self.assertTrue(video.read()[0])
            video.release()

    def test_a_missing_clip_leaves_no_file_behind(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "none.webm"
            self.assertEqual(convert(Path(folder) / "none.mp4", out), 0)
            self.assertFalse(out.exists())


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
