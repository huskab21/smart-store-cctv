"""cloud_upload.py without the internet: config parsing, the queue, and what one check sends.

    python test_cloud_upload.py
"""

import json
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import numpy as np

import cloud_upload as cu
import shelf


class Config(unittest.TestCase):
    def write(self, text):
        f = Path(tempfile.mkdtemp()) / "supabase.txt"
        f.write_text(text, encoding="utf-8")
        return f

    def test_missing_file_is_off(self):
        self.assertIsNone(cu.load_config(Path(tempfile.mkdtemp()) / "none.txt"))

    def test_needs_https_url_and_key(self):
        self.assertIsNone(cu.load_config(self.write("http://x.supabase.co\nkey\n")))
        self.assertIsNone(cu.load_config(self.write("https://x.supabase.co\n\n")))

    def test_defaults_and_safe_shop(self):
        cfg = cu.load_config(self.write("﻿https://x.supabase.co/\nsb_publishable_abc\nДэлгүүр 1 / A\n"))
        self.assertEqual(cfg["url"], "https://x.supabase.co")
        self.assertEqual(cfg["bucket"], "shelf-snapshots")
        self.assertEqual(cfg["shop"], "1_A")


class Queue(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.patch = mock.patch.object(cu, "QUEUE", self.dir / "q")
        self.patch.start()
        self.cfg = {"url": "https://x.supabase.co", "key": "k", "shop": "s", "bucket": "b"}

    def tearDown(self):
        self.patch.stop()

    def test_sent_pairs_leave_the_queue(self):
        sent = []
        with mock.patch.object(cu, "put", lambda cfg, path, body, kind: sent.append((path, kind))):
            cu.queue_pair("a", b"jpg", {"path": "s/2026-12-16/101010"})
            self.assertEqual(cu.send_queue(self.cfg), 1)
        self.assertEqual(sent, [("s/2026-12-16/101010.jpg", "image/jpeg"), ("s/2026-12-16/101010.json", "application/json")])
        self.assertEqual(list(cu.QUEUE.iterdir()), [])

    def test_offline_keeps_the_queue(self):
        def fail(*a):
            raise urllib.error.URLError("offline")
        with mock.patch.object(cu, "put", fail):
            cu.queue_pair("a", b"jpg", {"path": "s/d/1"})
            cu._run(self.cfg)
        self.assertEqual(len(list(cu.QUEUE.glob("*.json"))), 1)

    def test_queue_is_capped(self):
        with mock.patch.object(cu, "QUEUE_MAX", 3):
            for i in range(5):
                cu.queue_pair(f"n{i}", b"j", {"path": f"s/d/{i}"})
        self.assertEqual(sorted(p.stem for p in cu.QUEUE.glob("*.json")), ["n2", "n3", "n4"])

    def test_upload_check_off_without_config(self):
        with mock.patch.object(cu, "load_config", lambda: None):
            self.assertFalse(cu.upload_check(b"jpg", {}))
        self.assertFalse(cu.QUEUE.exists())  # nothing is kept when Supabase is off

    def test_upload_check_sends_in_background(self):
        done = threading.Event()
        sent = []
        def put(cfg, path, body, kind):
            sent.append(path)
            if path.endswith(".json"):
                done.set()
        with mock.patch.object(cu, "put", put):
            self.assertTrue(cu.upload_check(b"jpg", {"shelves": []}, cfg=self.cfg))
            self.assertTrue(done.wait(5))
        self.assertTrue(sent[0].startswith("s/") and sent[0].endswith(".jpg"))


class TrainingPair(unittest.TestCase):
    def test_every_shelf_is_read_and_picture_shrunk(self):
        frame = np.full((1080, 1920, 3), 120, np.uint8)
        ref = shelf.grab_gray(frame)
        shelves = [{"name": "1", "rect": {"x1": 0.1, "y1": 0.1, "x2": 0.4, "y2": 0.4}},
                   {"name": "2", "rect": {"x1": 0.5, "y1": 0.5, "x2": 0.9, "y2": 0.9}}]
        jpg, meta = shelf.training_pair(frame, ref, shelves)
        self.assertTrue(jpg.startswith(b"\xff\xd8"))
        self.assertEqual((meta["width"], meta["height"]), (1280, 720))
        self.assertEqual([s["name"] for s in meta["shelves"]], ["1", "2"])
        json.dumps(meta)  # goes to Storage as JSON


if __name__ == "__main__":
    unittest.main()
