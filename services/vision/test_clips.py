"""clips.py: what becomes a clip, its real speed, the daily limits, and that a clip leaves the disk only once it arrived.

    python test_clips.py
"""

import json
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

import clips

CFG = {"url": "https://x.supabase.co", "key": "sb_publishable_x", "shop": "shop-a", "bucket": "shelf-snapshots"}


def feed(saver, start: float, end: float, camera_fps: float = 25, marks=()) -> None:
    """Frames from `start` to `end` s as a camera sends them; marks: (seconds, event) raised on the way."""
    marks = sorted(marks)
    for i in range(round((end - start) * camera_fps)):
        t = start + i / camera_fps
        while marks and marks[0][0] <= t:
            saver.mark(*marks.pop(0))
        saver.add(np.full((448, 800, 3), i % 256, np.uint8), t)


def finished(folder: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


def video_info(folder: Path) -> tuple[float, int, float]:
    (path,) = [p for p in folder.glob("*.mp4") if p.name != clips.PART]
    video = cv2.VideoCapture(str(path))
    info = video.get(cv2.CAP_PROP_FRAME_COUNT), int(video.get(cv2.CAP_PROP_FRAME_WIDTH)), video.get(cv2.CAP_PROP_FPS)
    video.release()
    return info


class TempFolder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "ch5"
        self.saver = clips.ClipSaver(self.folder, "shop-a", "5")


class Recording(TempFolder):
    def test_clip_has_ten_frames_a_second_from_before_until_after_the_event(self):
        feed(self.saver, 0, 30, marks=[(12, "suspicious:pocket")])
        frames, width, fps = video_info(self.folder)
        self.assertEqual((width, fps), (800, 10))
        self.assertAlmostEqual(frames, (clips.BEFORE_S + clips.AFTER_S) * 10, delta=3)

    def test_slow_camera_still_plays_at_real_speed(self):
        feed(self.saver, 0, 30, camera_fps=4, marks=[(12, "suspicious:pocket")])
        frames, _, fps = video_info(self.folder)
        self.assertAlmostEqual(frames / fps, clips.BEFORE_S + clips.AFTER_S, delta=0.6)

    def test_meta_names_camera_kind_and_when_each_event_happened(self):
        feed(self.saver, 0, 40, marks=[(12, "picked"), (14, "suspicious:pocket"), (14, "theft")])
        (meta,) = finished(self.folder)
        self.assertEqual((meta["shop"], meta["camera"], meta["kind"], meta["label"]), ("shop-a", "5", "theft", None))
        self.assertEqual([e["event"] for e in meta["events"]], ["picked", "suspicious:pocket", "theft"])
        self.assertAlmostEqual(meta["events"][1]["s"], clips.BEFORE_S + 2, delta=0.3)
        self.assertRegex(meta["path"], r"^shop-a/ch5/\d{4}-\d\d-\d\d/\d{6}-theft$")

    def test_started_at_is_the_first_frame_not_the_event(self):
        before = time.time()
        feed(self.saver, 0, 30, marks=[(12, "theft")])
        (meta,) = finished(self.folder)
        started = time.mktime(time.strptime(meta["started_at"][:19], "%Y-%m-%dT%H:%M:%S"))
        # The fake clock outruns the wall clock: the clip's last frame was added "now", so it began a clip length before.
        self.assertAlmostEqual(started, before - clips.BEFORE_S - clips.AFTER_S, delta=3)

    def test_events_that_go_on_stop_at_the_longest_clip(self):
        feed(self.saver, 0, 100, marks=[(10 + i * 5, "suspicious:bag") for i in range(12)])
        self.assertGreaterEqual(len(finished(self.folder)), 2)
        longest = max(cv2.VideoCapture(str(p)).get(cv2.CAP_PROP_FRAME_COUNT) for p in self.folder.glob("*.mp4"))
        self.assertLessEqual(longest, clips.MAX_S * 10 + 2)

    def test_person_walking_by_makes_no_clip(self):
        feed(self.saver, 0, 30, marks=[(10, "enter"), (12, "leave"), (13, "put_back"), (14, "watchlist")])
        self.saver.close()
        self.assertEqual(finished(self.folder), [])

    def test_stream_drop_keeps_what_was_recorded(self):
        feed(self.saver, 0, 13, marks=[(12, "theft")])
        self.assertEqual(finished(self.folder), [])
        self.saver.close()
        self.assertEqual(len(finished(self.folder)), 1)

    def test_odd_sized_picture_is_recorded(self):
        for i in range(200):
            if i == 60:
                self.saver.mark(6, "theft")
            self.saver.add(np.zeros((359, 641, 3), np.uint8), i / 10)
        self.assertEqual(video_info(self.folder)[1], 640)

    def test_disk_trouble_never_reaches_the_theft_watch(self):
        with mock.patch.object(clips.cv2, "VideoWriter", side_effect=OSError("disk full")):
            feed(self.saver, 0, 30, marks=[(12, "theft")])
            self.saver.close()
        self.assertEqual(finished(self.folder), [])
        feed(self.saver, 30, 60, marks=[(42, "theft")])  # and the next clip works again
        self.assertEqual(len(finished(self.folder)), 1)


class Limits(TempFolder):
    def test_normal_clips_are_spread_out(self):
        feed(self.saver, 0, 200, camera_fps=10, marks=[(20, "picked"), (60, "picked"), (100, "picked")])
        self.assertEqual([m["kind"] for m in finished(self.folder)], ["normal"])

    def test_suspicious_clip_after_the_normal_one_is_still_taken(self):
        feed(self.saver, 0, 100, camera_fps=10, marks=[(20, "picked"), (60, "model:pocket")])
        self.assertEqual(sorted(m["kind"] for m in finished(self.folder)), ["normal", "suspicious"])

    def test_day_limit_holds_after_a_restart_and_thefts_have_their_own(self):
        with mock.patch.dict(clips.DAY_MAX, suspicious=1):
            feed(self.saver, 0, 40, camera_fps=10, marks=[(12, "suspicious:bag")])
            again = clips.ClipSaver(self.folder, "shop-a", "5")
            feed(again, 0, 80, camera_fps=10, marks=[(12, "suspicious:bag"), (50, "theft")])
        self.assertEqual(sorted(m["kind"] for m in finished(self.folder)), ["suspicious", "theft"])

    def test_clips_that_grow_into_thefts_stop_at_the_day_limit(self):
        marks = [(at, event) for start in range(20, 420, 40) for at, event in ((start, "suspicious:bag"), (start + 2, "theft"))]
        with mock.patch.dict(clips.DAY_MAX, suspicious=2, theft=1):
            feed(self.saver, 0, 440, camera_fps=10, marks=marks)
        self.assertEqual(len(finished(self.folder)), 3)

    def test_new_day_starts_from_zero(self):
        with mock.patch.dict(clips.DAY_MAX, theft=1):
            (self.folder / clips.COUNTS).write_text(json.dumps({"day": "2020-01-01", "theft": 1}), encoding="utf-8")
            feed(clips.ClipSaver(self.folder, "shop-a", "5"), 0, 30, marks=[(12, "theft")])
        self.assertEqual(len(finished(self.folder)), 1)

    def test_broken_counts_file_is_ignored(self):
        (self.folder / clips.COUNTS).write_text("{half", encoding="utf-8")
        feed(clips.ClipSaver(self.folder, "shop-a", "5"), 0, 30, marks=[(12, "theft")])
        self.assertEqual(len(finished(self.folder)), 1)

    def test_full_disk_budget_drops_the_oldest(self):
        feed(self.saver, 0, 30, marks=[(12, "theft")])
        clips.trim(self.folder, keep_mb=0)
        self.assertEqual([p.name for p in self.folder.iterdir()], [clips.COUNTS])


class Upload(TempFolder):
    def setUp(self):
        super().setUp()
        feed(self.saver, 0, 30, marks=[(12, "theft")])

    def test_sent_clip_leaves_the_disk(self):
        with mock.patch.object(clips.cloud_upload.urllib.request, "urlopen") as urlopen:
            self.assertEqual(clips.upload(self.folder, CFG), 1)
        sent = [call.args[0] for call in urlopen.call_args_list]
        for req, end, kind in zip(sent, (".mp4", ".json"), ("video/mp4", "application/json")):
            self.assertTrue(req.full_url.startswith("https://x.supabase.co/storage/v1/object/theft-clips/shop-a/ch5/"))
            self.assertTrue(req.full_url.endswith(end))
            self.assertEqual(req.get_header("Content-type"), kind)
        self.assertEqual([p.name for p in self.folder.iterdir()], [clips.COUNTS])

    def test_offline_keeps_the_clip(self):
        with mock.patch.object(clips.cloud_upload.urllib.request, "urlopen", side_effect=urllib.error.URLError("offline")):
            with self.assertRaises(urllib.error.URLError):
                clips.upload(self.folder, CFG)
        self.assertEqual(len(finished(self.folder)), 1)
        self.assertEqual(video_info(self.folder)[1], 800)


class Start(unittest.TestCase):
    def test_off_without_supabase_txt(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(clips, "APP", Path(tmp)):
            self.assertIsNone(clips.start("5"))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_unreadable_setup_turns_clips_off_not_the_theft_watch(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(clips, "APP", Path(tmp)):
            (Path(tmp) / "supabase.txt").write_bytes(b"https://x\xff\xfe\nkey\n")
            self.assertIsNone(clips.start("5"))


if __name__ == "__main__":
    unittest.main()
