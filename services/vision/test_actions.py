import unittest

import numpy as np

import actions


def standing_pose(shift: float = 0.0, scale: float = 1.0) -> np.ndarray:
    pose = np.full((33, 2), 0.5)
    pose[[11, 12]] = [[0.45, 0.4], [0.55, 0.4]]
    pose[[23, 24]] = [[0.46, 0.6], [0.54, 0.6]]
    pose[[15, 16]] = [[0.4, 0.6], [0.6, 0.6]]
    return (pose - 0.5) * scale + 0.5 + shift


class FeatureTest(unittest.TestCase):
    def test_same_pose_far_or_near_gives_same_features(self):
        near = actions.window_features(np.array([standing_pose()] * 10))
        far = actions.window_features(np.array([standing_pose(0.2, 0.4)] * 10))
        np.testing.assert_allclose(near, far, atol=1e-6)

    def test_window_with_person_mostly_missing_is_skipped(self):
        poses = np.array([standing_pose()] * 10)
        poses[:4] = np.nan
        self.assertIsNone(actions.window_features(poses))


class LabelTest(unittest.TestCase):
    events = [(3.0, 6.0, "pocket"), (10.0, 11.0, "walkout")]

    def test_window_inside_event_gets_its_label(self):
        self.assertEqual(actions.window_label(4.0, self.events), "pocket")

    def test_far_from_events_is_normal_and_edges_are_skipped(self):
        self.assertEqual(actions.window_label(0.0, self.events), "normal")
        self.assertIsNone(actions.window_label(6.2, self.events))  # centre 6.7 s, too close to the event
        self.assertIsNone(actions.window_label(10.0, self.events))  # walkout is not a pose action

    def test_clip_samples_slides_over_the_clip(self):
        poses = np.array([standing_pose()] * 80)  # 8 s at 10 fps
        _, labels = actions.clip_samples(poses, [(3.0, 6.0, "pocket")])
        self.assertIn("pocket", labels)
        self.assertIn("normal", labels)


if __name__ == "__main__":
    unittest.main()
