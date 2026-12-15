"""The parts of train.py that decide scores and alerts (no video, no model needed)."""

import dataclasses
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

import action_features as af
import train


def clip(events, seconds=10.0) -> train.Clip:
    return train.Clip("set/clip.mp4", None, events, np.zeros((int(seconds * af.FPS), 33, 3), dtype=np.float32), 4 / 3)


class LabelTest(unittest.TestCase):
    def test_rows_of_one_label_that_overlap_become_one_event(self):
        events = [(1.0, 10.17, "pocket"), (1.03, 10.1, "pocket"), (0.0, 0.5, "normal"), (12.0, 13.0, "pocket")]
        self.assertEqual(train.merge_events(events), [(0.0, 0.5, "normal"), (1.0, 10.17, "pocket"), (12.0, 13.0, "pocket")])

    def test_a_jump_of_the_hip_centre_is_another_person(self):
        poses = np.full((af.WINDOW, 33, 3), 0.5)
        self.assertTrue(train.steady(poses, 1.0))
        poses[8:, :, 0] = 0.9
        self.assertFalse(train.steady(poses, 1.0))


class PoseFramesTest(unittest.TestCase):
    def test_a_clip_is_read_ten_times_a_second(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "clip.mp4"
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (64, 48))
            for shade in range(45):  # 1.5 s at 30 frames a second
                writer.write(np.full((48, 64, 3), shade * 5, dtype=np.uint8))
            writer.release()
            frames = list(train.pose_frames(path))
        self.assertEqual(len(frames), 15)
        self.assertEqual([round(seconds, 2) for seconds, _ in frames[:4]], [0.0, 0.1, 0.2, 0.3])
        self.assertEqual(frames[0][1].shape, (48, 64, 3))


class AlertTest(unittest.TestCase):
    rows = [(1.0, 0.9), (1.2, 0.9), (1.4, None), (1.6, 0.9), (1.8, 0.9), (2.0, 0.9), (2.2, 0.9), (2.4, 0.9), (2.6, 0.9)]

    def test_alert_needs_hits_in_a_row_and_then_rests(self):
        self.assertEqual(train.alert_times(self.rows, 0.8, hits=3, cooldown_s=5.0), [2.0])  # the gap at 1.4 s resets
        self.assertEqual(train.alert_times(self.rows, 0.8, hits=3, cooldown_s=0.5), [2.0, 2.6])
        self.assertEqual(train.alert_times(self.rows, 0.95, hits=3), [])

    def test_score_counts_caught_thefts_and_false_alerts(self):
        theft, shopper = clip([(1.5, 3.0, "pocket")]), clip([(0.0, 10.0, "normal")])
        score = train.alert_score([theft, shopper], [self.rows, self.rows], 0.8)
        self.assertEqual((score["thefts"], score["caught"], score["normalClips"], score["normalClipsAlerting"]), (1, 1, 1, 1))
        quiet = train.alert_score([theft, shopper], [self.rows, [(t, 0.1) for t, _ in self.rows]], 0.8)
        self.assertEqual((quiet["caught"], quiet["normalClipsAlerting"], quiet["falseAlertsPerHour"]), (1, 0, 0.0))

    def test_only_labelled_time_is_judged(self):
        # alerts at 2.0 s (inside the theft) and, with a short rest, at 2.6 s; "unsure" and unlabelled time do not count
        mixed = clip([(0.0, 1.0, "normal"), (1.5, 2.1, "pocket"), (5.0, 6.0, "unsure")])
        score = train.alert_score([mixed], [self.rows], 0.8)
        self.assertEqual((score["thefts"], score["caught"], score["normalClips"], score["falseAlertsPerHour"]), (1, 1, 0, 0.0))
        early = clip([(0.0, 2.05, "normal"), (4.0, 5.0, "bag")])
        score = train.alert_score([early], [self.rows], 0.8)  # the alert at 2.0 s falls in the normal row
        self.assertEqual((score["caught"], score["falseAlertsPerHour"]), (0, round(1 / (2.05 / 3600), 1)))
        unsure = clip([(0.0, 10.0, "unsure")])
        score = train.alert_score([unsure], [self.rows], 0.8)
        self.assertEqual((score["thefts"], score["normalClips"], score["falseAlertsPerHour"]), (0, 0, 0.0))

    def test_bar_is_raised_until_normal_clips_stay_quiet(self):
        theft, shopper = clip([(1.5, 3.0, "pocket")]), clip([(0.0, 10.0, "normal")])
        chosen = train.choose_bar([theft, shopper], [self.rows, [(t, 0.6) for t, _ in self.rows]])
        self.assertEqual((chosen["minProb"], chosen["caught"], chosen["normalClipsAlerting"]), (0.61, 1, 0))

    def test_each_kind_of_poses_gets_its_own_bar(self):
        # one normal clip read two ways: read inside the detector's box it scores higher than read from the frame
        frame = clip([(0.0, 10.0, "normal")])
        boxes = dataclasses.replace(frame, source="boxes")
        calm, restless = [(t, 0.4) for t, _ in self.rows], [(t, 0.7) for t, _ in self.rows]
        self.assertEqual(train.choose_bar([frame], [calm])["minProb"], 0.41)
        self.assertEqual(train.source_bars([frame, boxes], [calm, restless]), {"frame": 0.41, "boxes": 0.71})
        self.assertEqual(train.source_bars([frame], [calm]), {"frame": 0.41})
        clips, chances = train.of_source([frame, boxes], [calm, restless], "boxes")
        self.assertIs(clips[0], boxes)
        self.assertEqual(chances, [restless])


if __name__ == "__main__":
    unittest.main()
