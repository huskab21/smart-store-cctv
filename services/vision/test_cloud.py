import base64
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

from clip_worker import alert_events, parse_clip_name, prune
from dashboard import clip_path, make_handler, read_alerts
from detect import emit


class ClipWorkerTest(unittest.TestCase):
    def test_clip_name_gives_camera_and_dvr_time(self):
        self.assertEqual(parse_clip_name(Path("shelf_cam_20261209T140305.mp4")), ("shelf_cam", datetime(2026, 12, 9, 14, 3, 5)))
        for bad in ("20261209T140305.mp4", "cam_yesterday.mp4"):
            with self.assertRaises(ValueError):
                parse_clip_name(Path(bad))

    def test_only_hiding_and_watchlist_are_alerts(self):
        lines = [
            '{"t": 1, "event": "enter"}',
            '{"t": 2, "event": "suspicious:pocket"}',
            "not json",
            '{"t": 3, "event": "watchlist", "name": "A"}',
            "[1, 2]",
        ]
        self.assertEqual([e["t"] for e in alert_events(lines)], [2, 3])

    def test_prune_deletes_only_old_clips(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp, "old.mp4"), Path(tmp, "new.mp4")
            old.write_bytes(b"x")
            new.write_bytes(b"x")
            os.utime(old, (0, 0))
            prune(Path(tmp), keep_days=30, now=40 * 86400)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["new.mp4"])

    def test_emit_uses_clip_start_plus_t(self):
        with redirect_stdout(io.StringIO()) as out:
            at = emit({"t": 75.5, "event": "enter"}, datetime(2026, 12, 9, 23, 59, 0))
        self.assertEqual(at, "2026-12-10 00:00:15")
        self.assertEqual(json.loads(out.getvalue())["at"], at)


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "alerts").mkdir()
        (self.root / "alerts" / "cam_20261209T140305.mp4").write_bytes(b"video")
        (self.root / "secret.mp4").write_bytes(b"secret")
        lines = [{"clip": "gone_20261201T000000.mp4", "events": []}, {"clip": "cam_20261209T140305.mp4", "camera": "cam", "events": []}]
        (self.root / "alerts.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\nbroken\n")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root, "correct horse battery"))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, path, password="correct horse battery", data=None, origin=None):
        req = urllib.request.Request(self.url + path, data=data)
        req.add_header("Authorization", "Basic " + base64.b64encode(f"owner:{password}".encode()).decode())
        if origin:
            req.add_header("Origin", origin)
        try:
            with urllib.request.urlopen(req) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def test_lists_only_alerts_whose_clip_exists(self):
        self.assertEqual([a["clip"] for a in read_alerts(self.root)], ["cam_20261209T140305.mp4"])

    def test_clip_path_stays_inside_alerts(self):
        for name in ("../secret.mp4", "alerts/cam_20261209T140305.mp4", "", "x.txt"):
            self.assertIsNone(clip_path(self.root, name))
        self.assertEqual(clip_path(self.root, "cam_20261209T140305.mp4").read_bytes(), b"video")

    def test_wrong_password_is_refused(self):
        self.assertEqual(self.request("/", password="guess")[0], 401)
        self.assertEqual(self.request("/clips/cam_20261209T140305.mp4", password="guess")[0], 401)

    def test_serves_page_and_clip(self):
        status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("cam_20261209T140305.mp4", body.decode())
        self.assertEqual(self.request("/clips/cam_20261209T140305.mp4"), (200, b"video"))
        self.assertEqual(self.request("/clips/..%2Fsecret.mp4")[0], 404)

    def test_feedback_is_saved_and_validated(self):
        ok = b"clip=cam_20261209T140305.mp4&verdict=false"
        self.assertEqual(self.request("/feedback", data=ok)[0], 200)  # 303 is followed back to the page
        self.assertEqual(self.request("/feedback", data=b"clip=../secret.mp4&verdict=false")[0], 400)
        self.assertEqual(self.request("/feedback", data=ok, origin="https://evil.example")[0], 403)
        rows = (self.root / "feedback.csv").read_text().splitlines()
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].startswith("cam_20261209T140305.mp4,false,"))


if __name__ == "__main__":
    unittest.main()
