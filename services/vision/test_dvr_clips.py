"""dvr_clips.py without a DVR or the internet: the playback URL, the DVR's clock and the upload queue.

    python test_dvr_clips.py
"""

import tempfile
import unittest
import urllib.error
from datetime import datetime
from pathlib import Path
from unittest import mock

import dvr_clips as dc

LIVE = "rtsp://u:p@192.168.1.107:554/cam/realmonitor?channel=1&subtype=1"
CFG = {"url": "https://x.supabase.co", "key": "k", "shop": "s", "bucket": "daily-hours"}


class PlaybackUrl(unittest.TestCase):
    def test_dahua_playback_of_the_live_url(self):
        url = dc.playback_url(LIVE, datetime(2026, 12, 16, 9, 59, 50), 20)
        self.assertEqual(url, "rtsp://u:p@192.168.1.107:554/cam/playback?channel=1&subtype=1"
                              "&starttime=2026_12_16_09_59_50&endtime=2026_12_16_10_00_10")

    def test_other_dvrs_are_refused(self):
        with self.assertRaises(ValueError):
            dc.playback_url("rtsp://u:p@10.0.0.2:554/Streaming/Channels/101", datetime(2026, 12, 16), 20)


class DvrClock(unittest.TestCase):
    def reply(self, body):
        opener = mock.Mock()
        opener.open.return_value.__enter__ = lambda me: mock.Mock(read=lambda n: body)
        opener.open.return_value.__exit__ = lambda me, *a: None
        return mock.patch.object(dc.urllib.request, "build_opener", lambda *h: opener)

    def test_reads_the_dahua_time(self):
        with self.reply(b"result=2026-12-17 11:52:07\r\n"):
            self.assertEqual(dc.dvr_clock(LIVE), datetime(2026, 12, 17, 11, 52, 7))

    def test_no_answer_is_none(self):
        with self.reply(b"Error\r\nBad Request!\r\n"):
            self.assertIsNone(dc.dvr_clock(LIVE))
        def fail(*a, **k):
            raise urllib.error.URLError("no route")
        with mock.patch.object(dc.urllib.request, "build_opener", lambda *h: mock.Mock(open=fail)):
            self.assertIsNone(dc.dvr_clock(LIVE))


class Queue(unittest.TestCase):
    def setUp(self):
        self.queue = Path(tempfile.mkdtemp()) / "q"
        self.queue.mkdir()

    def clip(self, name):
        mp4 = self.queue / f"{name}.mp4"
        mp4.write_bytes(b"mp4")
        dc.queue_clip(mp4, {"path": f"s/2026-12-17/{name}", "label": None}, self.queue)

    def test_sent_clips_leave_the_queue(self):
        sent = []
        with mock.patch.object(dc, "put", lambda cfg, path, body, kind: sent.append((path, kind))):
            self.clip("ch1-1830-00")
            self.assertEqual(dc.send_queue(CFG, self.queue), 1)
        self.assertEqual(sent, [("s/2026-12-17/ch1-1830-00.mp4", "video/mp4"),
                                ("s/2026-12-17/ch1-1830-00.json", "application/json")])
        self.assertEqual(list(self.queue.iterdir()), [])

    def test_offline_keeps_the_clip(self):
        def fail(*a):
            raise urllib.error.URLError("offline")
        self.clip("a")
        with mock.patch.object(dc, "put", fail), self.assertRaises(urllib.error.URLError):
            dc.send_queue(CFG, self.queue)
        self.assertEqual([p.name for p in sorted(self.queue.iterdir())], ["a.json", "a.mp4"])

    def test_queue_is_capped(self):
        with mock.patch.object(dc, "QUEUE_MAX", 2):
            for i in range(4):
                self.clip(f"n{i}")
        self.assertEqual(sorted(p.stem for p in self.queue.glob("*.mp4")), ["n2", "n3"])


if __name__ == "__main__":
    unittest.main()
