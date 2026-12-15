import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from alerts import photo_form
from shelf import alert_text, load_shelves, photo, to_alert
from shelf_check import GRAB_HEIGHT, GRAB_WIDTH, check_zone, grab_gray

FIXTURE = Path(__file__).resolve().parents[2] / "landing" / "shelf" / "shelf-fixture.json"


class FixtureTest(unittest.TestCase):
    def test_same_numbers_as_the_browser(self):
        fx = json.loads(FIXTURE.read_text())
        shape = (fx["height"], fx["width"])
        ref = np.array(fx["ref"], dtype=np.uint8).reshape(shape)
        for case in fx["cases"]:
            cur = np.array(case["cur"], dtype=np.uint8).reshape(shape)
            for want in case["results"]:
                got = check_zone(ref, cur, want["rect"])
                with self.subTest(case=case["name"], rect=want["rect"]):
                    self.assertEqual(got["status"], want["status"])
                    for key in ("changed", "refEdges", "curEdges", "fill"):
                        self.assertAlmostEqual(got[key], want[key], places=9, msg=key)


class GrabTest(unittest.TestCase):
    def test_wide_frame_keeps_the_centre(self):
        frame = np.zeros((720, 1280, 3), np.uint8)
        frame[:, 160:1120] = 255  # the centre 4:3 part (960 wide) is white, the sides black
        gray = grab_gray(frame)
        self.assertEqual(gray.shape, (GRAB_HEIGHT, GRAB_WIDTH))
        self.assertEqual(int(gray.min()), 255)


class AlertTest(unittest.TestCase):
    def test_alerts_once_after_two_low_reads_and_again_after_restock(self):
        low = {0: {}}
        new, alerted = to_alert(set(), low, {})  # low once, then fine: a person stood in front
        self.assertEqual((new, alerted), (set(), set()))
        new, alerted = to_alert(set(), low, low)
        self.assertEqual((new, alerted), ({0}, {0}))
        new, alerted = to_alert(alerted, low, low)  # still low next check: no second message
        self.assertEqual((new, alerted), (set(), {0}))
        new, alerted = to_alert(alerted, {}, {})  # restocked
        self.assertEqual(alerted, set())
        self.assertEqual(to_alert(alerted, low, low)[0], {0})

    def test_text_names_shelf_and_product(self):
        shelves = [{"name": "Ундаа", "rect": {}}, {"name": "2-р тавиур · Кока-Кола 1.5л", "rect": {}}]
        text = alert_text(shelves, {1: {"status": "low", "fill": 0.18}}, {1})
        self.assertIn("2. 2-р тавиур · Кока-Кола 1.5л: дуусч байна (~18% үлдсэн)", text)

    def test_photo_is_a_jpeg(self):
        shelves = [{"name": "a", "rect": {"x1": 0.1, "y1": 0.1, "x2": 0.5, "y2": 0.5}}]
        self.assertTrue(photo(np.zeros((480, 640, 3), np.uint8), shelves, {0}).startswith(b"\xff\xd8"))

    def test_photo_form_holds_caption_and_picture(self):
        body, kind = photo_form("42", "Тавиур", b"\xff\xd8jpg")
        boundary = kind.split("boundary=")[1]
        self.assertIn("Тавиур".encode(), body)
        self.assertIn(b"\xff\xd8jpg", body)
        self.assertTrue(body.endswith(f"--{boundary}--\r\n".encode()))


class LoadTest(unittest.TestCase):
    def test_skips_broken_entries(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "shelves.json"
        good = {"name": "Талх", "rect": {"x1": 0, "y1": 0, "x2": 0.5, "y2": 0.5}}
        path.write_text(json.dumps({"shelves": [good, {"name": "no rect"}, {"rect": good["rect"]}]}), encoding="utf-8")
        self.assertEqual(load_shelves(path), [good])


if __name__ == "__main__":
    unittest.main()
