"""event_clips.py without a DVR or the internet: the playback URL, the limits, the queue and when clips are on.

    python test_event_clips.py
"""

import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import event_clips as ec

LIVE = "rtsp://u:p@192.168.1.107:554/cam/realmonitor?channel=1&subtype=1"
CFG = {"url": "https://x.supabase.co", "key": "k", "shop": "s", "bucket": "shelf-snapshots"}


class PlaybackUrl(unittest.TestCase):
    def test_dahua_playback_of_the_live_url(self):
        url = ec.playback_url(LIVE, datetime(2026, 12, 16, 9, 59, 50), 20)
        self.assertEqual(url, "rtsp://u:p@192.168.1.107:554/cam/playback?channel=1&subtype=1"
                              "&starttime=2026_12_16_09_59_50&endtime=2026_12_16_10_00_10")


    def test_other_dvrs_are_refused(self):
        with self.assertRaises(ValueError):
            ec.playback_url("rtsp://u:p@10.0.0.2:554/Streaming/Channels/101", datetime(2026, 12, 16), 20)


class DvrClock(unittest.TestCase):
    def reply(self, body):
        opener = mock.Mock()
        opener.open.return_value.__enter__ = lambda me: mock.Mock(read=lambda n: body)
        opener.open.return_value.__exit__ = lambda me, *a: None
        return mock.patch.object(ec.urllib.request, "build_opener", lambda *h: opener)

    def test_reads_the_dahua_time(self):
        with self.reply(b"result=2026-12-17 11:52:07\r\n"):
            self.assertEqual(ec.dvr_clock(LIVE), datetime(2026, 12, 17, 11, 52, 7))

    def test_no_answer_is_none(self):
        with self.reply(b"Error\r\nBad Request!\r\n"):
            self.assertIsNone(ec.dvr_clock(LIVE))
        def fail(*a, **k):
            raise urllib.error.URLError("no route")
        with mock.patch.object(ec.urllib.request, "build_opener", lambda *h: mock.Mock(open=fail)):
            self.assertIsNone(ec.dvr_clock(LIVE))

    def test_clip_is_asked_in_dvr_time(self):
        clips = ec.EventClips(LIVE, "1", CFG)
        urls = []
        at = datetime(2026, 12, 17, 10, 0, 0)
        dvr = datetime.now() + timedelta(minutes=3, seconds=20)  # the DVR runs 3:20 ahead
        with mock.patch.object(ec, "dvr_clock", lambda live: dvr), mock.patch.object(ec.time, "sleep", lambda s: None), \
                mock.patch.object(ec, "cut", lambda url, seconds, out: urls.append(url) and False):
            clips._save(at, 3, 7, [])
        self.assertIn("starttime=2026_12_17_10_03_10&endtime=2026_12_17_10_03_30", urls[0])

    def test_clock_read_once_an_hour(self):
        clips = ec.EventClips(LIVE, "1", CFG)
        reads = []
        with mock.patch.object(ec, "dvr_clock", lambda live: reads.append(1)):
            clips.dvr_offset()
            clips.dvr_offset()
        self.assertEqual(len(reads), 1)


class Start(unittest.TestCase):
    def test_off_without_config_ffmpeg_or_dahua(self):
        with mock.patch.object(ec, "load_config", lambda: None), mock.patch.object(ec.shutil, "which", lambda n: "ffmpeg"):
            self.assertIsNone(ec.EventClips.start(LIVE, "1"))
        with mock.patch.object(ec, "load_config", lambda: CFG), mock.patch.object(ec.shutil, "which", lambda n: None):
            self.assertIsNone(ec.EventClips.start(LIVE, "1"))
        with mock.patch.object(ec, "load_config", lambda: CFG), mock.patch.object(ec.shutil, "which", lambda n: "ffmpeg"):
            self.assertIsNone(ec.EventClips.start("0", "1"))  # the PC's webcam has no recording to cut from

    def test_on_uses_its_own_bucket(self):
        with mock.patch.object(ec, "load_config", lambda: CFG), mock.patch.object(ec.shutil, "which", lambda n: "ffmpeg"), \
                mock.patch.object(ec, "_send", lambda cfg: None):
            clips = ec.EventClips.start(LIVE, "1")
        self.assertEqual(clips.cfg["bucket"], "event-clips")


class Limits(unittest.TestCase):
    def setUp(self):
        self.clips = ec.EventClips(LIVE, "1", CFG)
        self.started = []
        patch = mock.patch.object(ec.threading, "Thread", lambda target, args: mock.Mock(start=lambda: self.started.append(args)))
        patch.start()
        self.addCleanup(patch.stop)

    def test_one_clip_per_person_a_minute(self):
        self.assertTrue(self.clips.event(3, 7, ["shelf_to_conceal"]))
        self.assertFalse(self.clips.event(3, 10, ["shelf_to_conceal", "shelf_reach"]))
        self.assertTrue(self.clips.event(4, 7, ["model_conceal"]))
        self.assertEqual(len(self.started), 2)

    def test_day_cap(self):
        with mock.patch.object(ec, "DAY_MAX", 2):
            results = [self.clips.event(track, 7, []) for track in range(4)]
        self.assertEqual(results, [True, True, False, False])


class Queue(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(ec, "QUEUE", Path(tempfile.mkdtemp()) / "q")
        patch.start()
        self.addCleanup(patch.stop)
        ec.QUEUE.mkdir()

    def clip(self, name):
        mp4 = ec.QUEUE / f"{name}.mp4"
        mp4.write_bytes(b"mp4")
        ec.queue_clip(mp4, {"path": f"s/2026-12-16/{name}", "label": None})

    def test_sent_clips_leave_the_queue(self):
        sent = []
        with mock.patch.object(ec, "put", lambda cfg, path, body, kind: sent.append((path, kind))):
            self.clip("ch1-100000-3")
            self.assertEqual(ec.send_queue(CFG), 1)
        self.assertEqual(sent, [("s/2026-12-16/ch1-100000-3.mp4", "video/mp4"),
                                ("s/2026-12-16/ch1-100000-3.json", "application/json")])
        self.assertEqual(list(ec.QUEUE.iterdir()), [])

    def test_offline_keeps_the_clip(self):
        def fail(*a):
            raise urllib.error.URLError("offline")
        with mock.patch.object(ec, "put", fail):
            self.clip("a")
            ec._send(CFG)
        self.assertEqual([p.name for p in sorted(ec.QUEUE.iterdir())], ["a.json", "a.mp4"])

    def test_queue_is_capped(self):
        with mock.patch.object(ec, "QUEUE_MAX", 2):
            for i in range(4):
                self.clip(f"n{i}")
        self.assertEqual(sorted(p.stem for p in ec.QUEUE.glob("*.mp4")), ["n2", "n3"])


if __name__ == "__main__":
    unittest.main()
