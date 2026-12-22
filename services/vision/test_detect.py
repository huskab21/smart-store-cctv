import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from detect import between_frames, model_text, one_ring, parse_zone
from labels import draw_people, person_label
from measure import suggest_rate
from web_clip import convert
from pick_zone import outlines, to_zone
from rules import in_polygon
from shelf_change import CHECK_S, ShelfChange
from detector import PERSON_COLUMN, MotionGate, detect_people


class ParseZoneTest(unittest.TestCase):
    def test_scales_to_pixels(self):
        zone = parse_zone('[{"x":0,"y":0},{"x":1,"y":0},{"x":0.5,"y":0.5}]', 640, 480)
        self.assertEqual([r.tolist() for r in zone], [[[0, 0], [640, 0], [320, 240]]])

    def test_rejects_bad_zones(self):
        for text in ('[{"x":0,"y":0},{"x":1,"y":1}]', '[{"x":2,"y":0},{"x":1,"y":0},{"x":0,"y":1}]', '{"x":0}', '[]',
                     '[[{"x":0,"y":0},{"x":1,"y":0},{"x":0,"y":1}],[{"x":0,"y":0}]]'):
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
        self.assertEqual(parse_zone(text, 640, 480)[0].tolist(), [list(c) for c in corners])

    def test_box_dragged_past_the_edge_is_saved_inside_the_picture(self):
        text = json.dumps(to_zone([(-30, 48), (700, 50), (320, 500)], 640, 480))
        self.assertEqual(parse_zone(text, 640, 480)[0].tolist(), [[0, 48], [640, 50], [320, 480]])

    def test_two_painted_shelves_keep_the_aisle_between_them_out(self):
        mask = np.zeros((480, 640), np.uint8)
        cv2.circle(mask, (150, 200), 60, 255, -1)  # two brush blobs with an aisle between
        cv2.line(mask, (400, 100), (560, 380), 255, 50)
        cv2.circle(mask, (30, 440), 20, 255, -1)
        cv2.circle(mask, (600, 40), 6, 255, -1)  # a slip of the hand: too small to be a shelf
        text = json.dumps([to_zone(ring, 640, 480) for ring in outlines(mask)])
        rings = parse_zone(text, 640, 480)
        self.assertEqual(len(rings), 3)
        shelf = one_ring(rings, 640, 480)  # what rules.py asks about a hand
        for x, y, inside in ((150, 200, True), (480, 240, True), (30, 440, True), (290, 220, False), (150, 400, False),
                             (600, 100, False), (5, 5, False), (100, 330, False)):
            self.assertEqual(in_polygon((x / 640, y / 480), shelf), inside, (x, y))
        again = np.zeros_like(mask)
        for ring in rings:
            cv2.fillPoly(again, [ring], 255)
        self.assertLess(np.count_nonzero(again != mask) / np.count_nonzero(mask), 0.04)  # the outline keeps the paint


class ShelfChangeTest(unittest.TestCase):
    RING = [{"x": 0.1, "y": 0.1}, {"x": 0.5, "y": 0.1}, {"x": 0.5, "y": 0.6}, {"x": 0.1, "y": 0.6}]

    def setUp(self):
        rng = np.random.default_rng(1)
        self.full = np.repeat(np.repeat(rng.integers(0, 255, (60, 80, 1), np.uint8), 8, 0), 8, 1).repeat(3, 2)  # products
        self.other = np.repeat(np.repeat(rng.integers(0, 255, (60, 80, 1), np.uint8), 8, 0), 8, 1).repeat(3, 2)
        self.emptied = self.full.copy()  # only the painted part looks different
        self.emptied[48:288, 64:320] = self.other[48:288, 64:320]
        self.nobody = np.zeros((0, 4))

    def test_reports_once_after_two_reads(self):
        watch = ShelfChange([self.RING])
        seen = [watch.step(f, i * CHECK_S, self.nobody) for i, f in enumerate([self.full, self.full, self.emptied, self.emptied, self.emptied])]
        self.assertEqual([len(s) for s in seen], [0, 0, 0, 1, 0])
        self.assertEqual(seen[3][0][0], 1)
        self.assertGreaterEqual(seen[3][0][1], 0.8)

    def test_whole_picture_changing_is_the_light_not_the_shelf(self):
        watch = ShelfChange([self.RING])
        frames = [self.full, self.other, self.other, self.other]  # night mode: everything looks different
        self.assertEqual([watch.step(f, i * CHECK_S, self.nobody) for i, f in enumerate(frames)], [[]] * 4)

    def test_brighter_light_and_a_small_change_are_not_reports(self):
        watch = ShelfChange([self.RING])
        some = self.full.copy()
        some[48:200, 64:160] = self.other[48:200, 64:160]  # about a third of the part
        brighter = cv2.add(self.full, 25)
        frames = [self.full, some, some, brighter, brighter]
        self.assertEqual([watch.step(f, i * CHECK_S, self.nobody) for i, f in enumerate(frames)], [[]] * 5)

    def test_person_in_front_and_calls_between_checks_are_skipped(self):
        watch = ShelfChange([self.RING])
        person = np.array([[0.3, 0.2, 0.6, 0.9]])
        watch.step(self.full, 0, self.nobody)
        self.assertEqual([watch.step(self.emptied, t, person) for t in (2, 4, 6)], [[]] * 3)
        self.assertEqual(watch.step(self.emptied, 8, self.nobody), [])
        self.assertEqual(watch.step(self.emptied, 8.5, self.nobody), [])  # too soon: not a second read
        self.assertEqual(len(watch.step(self.emptied, 10, self.nobody)), 1)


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
        boxes = np.array([[20, 60, 80, 150], [120, 60, 180, 150]], dtype=np.float32)
        texts = [person_label(1, False, None), person_label(2, True, 0.9)]  # the second label runs past the right edge
        view = draw_people(np.zeros((160, 200, 3), dtype=np.uint8), boxes, np.array([0, 1]), texts)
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


class RtmPoseMaths(unittest.TestCase):
    def test_crop_keeps_model_shape(self):
        from poses import RTM_PADDING, RTM_SIZE, rtm_crop

        center, scale = rtm_crop(np.array([100, 50, 140, 250]))  # tall box: height decides
        self.assertEqual(center.tolist(), [120, 150])
        self.assertAlmostEqual(scale[1], 200 * RTM_PADDING)
        self.assertAlmostEqual(scale[0] / scale[1], RTM_SIZE[0] / RTM_SIZE[1])
        center, scale = rtm_crop(np.array([0, 0, 300, 100]))  # wide box: width decides
        self.assertAlmostEqual(scale[0], 300 * RTM_PADDING)

    def test_decode_maps_peak_back_to_frame(self):
        from poses import RTM_SIMCC_SPLIT, RTM_SIZE, rtm_decode

        simcc_x, simcc_y = np.zeros((17, int(RTM_SIZE[0] * RTM_SIMCC_SPLIT))), np.zeros((17, int(RTM_SIZE[1] * RTM_SIMCC_SPLIT)))
        simcc_x[:, RTM_SIZE[0]] = 0.8  # bin RTM_SIZE[0] = the middle of the input in x
        simcc_y[:, RTM_SIZE[1]] = 0.6
        points = rtm_decode(simcc_x, simcc_y, np.array([500.0, 300.0]), np.array([120.0, 160.0]))
        np.testing.assert_allclose(points[0], [500, 300, 0.7])

    def test_coco_lands_in_mediapipe_slots(self):
        from poses import coco_to_pose
        from rules import L_INDEX, L_WRIST, R_HIP

        points = np.zeros((17, 3))
        points[9] = [64, 48, 0.3]  # COCO left wrist at RTMPose's bar
        points[12] = [32, 96, 0.9]  # COCO right hip
        pose = coco_to_pose(points, 128, 96)
        self.assertEqual(len(pose), 33)
        self.assertEqual(pose[L_WRIST], (0.5, 0.5, 0.5))
        self.assertEqual(pose[R_HIP], (0.25, 1.0, 1.0))
        self.assertEqual(pose[L_INDEX][2], 0.0)  # COCO has no index knuckle: rules.py falls back to the wrist


class DefaultActionsTest(unittest.TestCase):
    def test_picks_the_first_model_taught_on_the_pose_reader(self):
        import detect

        with tempfile.TemporaryDirectory() as folder:
            boxes, rtm, broken = Path(folder, "boxes.json"), Path(folder, "rtm.json"), Path(folder, "broken.json")
            boxes.write_text(json.dumps({"alert": {"minProbFor": {"frame": 0.6, "boxes": 0.8}}}))
            rtm.write_text(json.dumps({"alert": {"minProbFor": {"rtm": 0.7}}}))
            broken.write_text("{")
            saved = detect.ACTION_MODELS
            detect.ACTION_MODELS = (Path(folder, "missing.json"), broken, boxes, rtm)
            try:
                self.assertEqual(detect.default_actions("rtm"), rtm)
                self.assertEqual(detect.default_actions("boxes"), boxes)
                self.assertIsNone(detect.default_actions("frame-only-elsewhere"))
            finally:
                detect.ACTION_MODELS = saved


if __name__ == "__main__":
    unittest.main()
