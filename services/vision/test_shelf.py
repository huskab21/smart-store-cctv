import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

from alerts import photo_form
import shelf
from shelf import alert_text, load_every, load_shelves, photo, to_alert
from shelf_check import GRAB_HEIGHT, GRAB_WIDTH, check_zone, grab_gray
import shelf_setup
from shelf_setup import make_handler, parse_setup

FIXTURE = Path(__file__).resolve().parents[2] / "landing" / "shelf" / "shelf-fixture.json"


class FixtureTest(unittest.TestCase):
    def test_same_numbers_as_the_browser(self):
        fx = json.loads(FIXTURE.read_text())
        shape = (fx["height"], fx["width"])
        ref = np.array(fx["ref"], dtype=np.uint8).reshape(shape)
        for case in fx["cases"]:
            cur = np.array(case["cur"], dtype=np.uint8).reshape(shape)
            for want in case["results"]:
                got = check_zone(ref, cur, want["rect"], outline=want.get("outline"))
                with self.subTest(case=case["name"], rect=want["rect"], outline=bool(want.get("outline"))):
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

    def test_photo_paints_only_the_low_shelf_red(self):
        shelves = [{"name": "a", "rect": {"x1": 0.1, "y1": 0.1, "x2": 0.4, "y2": 0.4}},
                   {"name": "b", "rect": {"x1": 0.5, "y1": 0.5, "x2": 0.9, "y2": 0.9},
                    "outline": [{"x": 0.5, "y": 0.5}, {"x": 0.9, "y": 0.5}, {"x": 0.5, "y": 0.9}]}]
        jpg = photo(np.full((480, 640, 3), 128, np.uint8), shelves, {1})
        img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
        b, g, r = (int(v) for v in img[int(480 * 0.6), int(640 * 0.6)])  # inside the low triangle
        self.assertGreater(r, b + 40)
        self.assertLess(abs(int(img[int(480 * 0.25), int(640 * 0.25)][2]) - 128), 10)  # the full shelf is not marked
        self.assertLess(abs(int(img[int(480 * 0.85), int(640 * 0.85)][2]) - 128), 10)  # outside the triangle, in its box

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


class SnapshotTest(unittest.TestCase):
    def test_skips_a_webcams_dark_start(self):
        frames = [np.full((4, 4, 3), v, np.uint8) for v in [2] * 50 + [140] * 20]

        class Cap:
            def read(self):
                return (True, frames.pop(0)) if frames else (False, None)

            def release(self):
                pass

        original = shelf.open_source
        shelf.open_source = lambda _source: Cap()
        self.addCleanup(setattr, shelf, "open_source", original)
        self.assertEqual(shelf.snapshot("0").mean(), 140)
        self.assertEqual(len(frames), 10)  # stopped after 10 lit frames


class SetupTest(unittest.TestCase):
    def test_parse_cleans_and_rejects(self):
        rect = {"x1": 0.1, "y1": 0.1, "x2": 0.5, "y2": 0.4}
        self.assertEqual(parse_setup(json.dumps({"shelves": [{"name": " Талх ", "rect": rect}], "every_min": 360}).encode()),
                         {"shelves": [{"name": "Талх", "rect": rect}], "every_min": 360})
        self.assertEqual(parse_setup(json.dumps({"shelves": [{"name": "a", "rect": rect}]}).encode())["every_min"], 10)
        for bad in [b"nope", b"{}", json.dumps({"shelves": [{"name": "", "rect": rect}]}).encode(),
                    json.dumps({"shelves": [{"name": "a", "rect": {**rect, "x2": 1.5}}]}).encode(),
                    json.dumps({"shelves": [{"name": "a", "rect": {**rect, "x2": 0.1}}]}).encode(),
                    json.dumps({"shelves": [{"name": "a", "rect": {**rect, "x1": True}}]}).encode(),
                    json.dumps({"shelves": [{"name": "a", "rect": rect}], "every_min": 7}).encode()]:
            with self.assertRaises(ValueError):
                parse_setup(bad)

    def test_outline_sets_the_box_and_is_checked(self):
        tri = [{"x": 0.2, "y": 0.1}, {"x": 0.6, "y": 0.3}, {"x": 0.3, "y": 0.5}]
        got = parse_setup(json.dumps({"shelves": [{"name": "Ус", "rect": {}, "outline": tri}]}).encode())["shelves"][0]
        self.assertEqual(got, {"name": "Ус", "rect": {"x1": 0.2, "y1": 0.1, "x2": 0.6, "y2": 0.5}, "outline": tri})
        for bad in [tri[:2], [*tri[:2], {"x": 1.2, "y": 0.5}], [*tri[:2], {"x": "a", "y": 0.5}]]:
            with self.assertRaises(ValueError):
                parse_setup(json.dumps({"shelves": [{"name": "Ус", "outline": bad}]}).encode())

    def test_page_saves_the_shown_picture_and_checks(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        shelves_path = Path(tmp.name) / "shelves.json"
        frame = np.random.default_rng(1).integers(0, 255, (480, 640, 3), dtype=np.uint8)
        original = shelf_setup.snapshot
        shelf_setup.snapshot = lambda _source: frame
        self.addCleanup(setattr, shelf_setup, "snapshot", original)
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler("0", shelves_path))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_address[1]}"

        self.assertTrue(urllib.request.urlopen(url + "/frame.jpg").read().startswith(b"\xff\xd8"))
        body = json.dumps({"shelves": [{"name": "Кока-Кола", "rect": {"x1": 0.1, "y1": 0.1, "x2": 0.5, "y2": 0.5}}], "every_min": 20})
        urllib.request.urlopen(urllib.request.Request(url + "/save", body.encode(), method="POST"))
        self.assertEqual(load_shelves(shelves_path)[0]["name"], "Кока-Кола")
        self.assertTrue(shelves_path.with_name("reference.png").exists())
        self.assertEqual(load_every(shelves_path), 1200)
        self.assertEqual(json.loads(urllib.request.urlopen(url + "/shelves").read())["every_min"], 20)
        results = json.loads(urllib.request.urlopen(url + "/check").read())["results"]
        self.assertEqual((results[0]["name"], results[0]["status"]), ("Кока-Кола", "ok"))
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(urllib.request.Request(url + "/save", b'{"shelves": []}', method="POST"))
        self.assertEqual(err.exception.code, 400)

    def test_dvr_stream_stays_open_between_pictures(self):
        frame = np.random.default_rng(2).integers(0, 255, (480, 640, 3), dtype=np.uint8)
        opened = []

        class Stream:
            def __init__(self):
                self.open = True

            def isOpened(self):  # noqa: N802 - same name as cv2.VideoCapture
                return self.open

            def read(self):
                return True, frame

            def release(self):
                self.open = False

        def fake_open(_source):
            opened.append(Stream())
            return opened[-1]

        for name, fake in (("open_source", fake_open), ("IDLE_S", 0.2)):
            self.addCleanup(setattr, shelf_setup, name, getattr(shelf_setup, name))
            setattr(shelf_setup, name, fake)
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler("rtsp://dvr/1", Path("unused.json")))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_address[1]}/frame.jpg"

        for _ in range(3):
            self.assertTrue(urllib.request.urlopen(url).read().startswith(b"\xff\xd8"))
        self.assertEqual(len(opened), 1)  # one connection for three pictures
        for _ in range(50):  # closed again once the page stops asking
            if not opened[0].open:
                break
            threading.Event().wait(0.1)
        self.assertFalse(opened[0].open)
        urllib.request.urlopen(url).read()
        self.assertEqual(len(opened), 2)  # and reopened for the next picture


if __name__ == "__main__":
    unittest.main()
