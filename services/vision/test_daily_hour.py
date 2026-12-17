"""daily_hour.py and fetch_hours.py without a DVR or Supabase: which hour, which evening, cut, download, delete.

    python test_daily_hour.py
"""

import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import daily_hour as dh
import fetch_hours as fh

LIVE = "rtsp://u:p@192.168.1.107:554/cam/realmonitor?channel=1&subtype=1"
DAY = date(2026, 12, 17)


def log_with(*times):
    log = Path(tempfile.mkdtemp()) / "detect-ch1.log"
    lines = ["2026-12-17 08:00:00 start camera 1"]
    lines += [json.dumps({"at": f"2026-12-17 {t}", "cam": "1", "t": 1, "track": i, "event": "enter"}) for i, t in enumerate(times)]
    lines.append(json.dumps({"at": "2026-12-17 18:10:00", "cam": "1", "t": 1, "track": 99, "event": "leave"}))
    log.write_text("\n".join(lines), encoding="utf-8")
    return log


class WhichHour(unittest.TestCase):
    def test_candidates_stay_inside_the_window(self):
        self.assertEqual([s.strftime("%H:%M") for s in dh.candidates(DAY)], ["18:00", "18:30", "19:00"])

    def test_busiest_hour(self):
        log = log_with("18:05:00", "18:10:00", "18:20:00", "19:40:00")
        self.assertEqual(dh.busiest_start(log, DAY), datetime(2026, 12, 17, 18, 0))
        log = log_with("19:35:00", "19:40:00", "19:50:00", "18:05:00")
        self.assertEqual(dh.busiest_start(log, DAY), datetime(2026, 12, 17, 19, 0))

    def test_no_log_or_tie_takes_the_middle(self):
        self.assertEqual(dh.busiest_start(Path(tempfile.mkdtemp()) / "none.log", DAY), datetime(2026, 12, 17, 18, 30))
        self.assertEqual(dh.busiest_start(log_with("18:45:00"), DAY), datetime(2026, 12, 17, 18, 30))

    def test_other_days_do_not_count(self):
        log = log_with()
        log.write_text(json.dumps({"at": "2026-12-16 18:05:00", "event": "enter"}), encoding="utf-8")
        self.assertEqual(dh.busiest_start(log, DAY), datetime(2026, 12, 17, 18, 30))


class WhichEvening(unittest.TestCase):
    def test_today_only_after_its_window(self):
        self.assertEqual(dh.due_day(datetime(2026, 12, 17, 20, 40)), DAY)
        self.assertEqual(dh.due_day(datetime(2026, 12, 17, 19, 0)), DAY - timedelta(days=1))
        self.assertEqual(dh.due_day(datetime(2026, 12, 18, 9, 0)), DAY)  # log-in next morning catches up


class Cut(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(dh, "QUEUE", Path(tempfile.mkdtemp()) / "q")
        patch.start()
        self.addCleanup(patch.stop)

    def test_twelve_pieces_in_dvr_time(self):
        urls = []
        def cut(url, seconds, out):
            urls.append(url)
            out.write_bytes(b"mp4")
            return True
        with mock.patch.object(dh, "cut", cut):
            self.assertTrue(dh.cut_hour(LIVE, datetime(2026, 12, 17, 18, 30), 1, "shop", timedelta(seconds=-90)))
        self.assertEqual(len(urls), 12)
        self.assertIn("starttime=2026_12_17_18_28_30&endtime=2026_12_17_18_33_30", urls[0])
        self.assertIn("starttime=2026_12_17_19_23_30&endtime=2026_12_17_19_28_30", urls[-1])
        meta = json.loads((dh.QUEUE / "20261217-ch1-1830-11.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["path"], "shop/2026-12-17/ch1-1830-11")
        self.assertEqual(meta["start"], "2026-12-17T19:25:00")

    def test_stops_at_the_first_piece_the_dvr_refuses(self):
        with mock.patch.object(dh, "cut", lambda url, seconds, out: False):
            self.assertFalse(dh.cut_hour(LIVE, datetime(2026, 12, 17, 18, 30), 1, "shop", timedelta(0)))


class FakeStorage:
    def __init__(self, files):
        self.data = dict(files)
        self.deleted = []

    def files(self):
        return [(p, len(b)) for p, b in self.data.items()]

    def download(self, path):
        return self.data[path]

    def delete(self, paths):
        self.deleted += paths


class Fetch(unittest.TestCase):
    def test_downloads_then_deletes(self):
        out = Path(tempfile.mkdtemp())
        store = FakeStorage({"shop/2026-12-17/ch1-1830-00.mp4": b"abc", "shop/2026-12-17/ch1-1830-00.json": b"{}"})
        self.assertEqual(fh.fetch(store, out, keep=False), 2)
        self.assertEqual((out / "shop/2026-12-17/ch1-1830-00.mp4").read_bytes(), b"abc")
        self.assertEqual(sorted(store.deleted), sorted(store.data))

    def test_keep_and_short_download(self):
        out = Path(tempfile.mkdtemp())
        store = FakeStorage({"a/b.mp4": b"abc"})
        store.files = lambda: [("a/b.mp4", 10)]  # Supabase says 10 bytes, only 3 came
        self.assertEqual(fh.fetch(store, out, keep=False), 0)
        self.assertEqual(store.deleted, [])
        self.assertFalse((out / "a/b.mp4").exists())

    def test_env_file(self):
        env = Path(tempfile.mkdtemp()) / ".env.local"
        env.write_text('# team only\nSUPABASE_URL=https://x.supabase.co\nSUPABASE_SECRET_KEY="sb_secret_1"\n', encoding="utf-8")
        with mock.patch.dict(fh.os.environ, {}, clear=True):
            self.assertEqual(fh.load_env(env), {"SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SECRET_KEY": "sb_secret_1"})


if __name__ == "__main__":
    unittest.main()
