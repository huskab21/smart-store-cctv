"""The pose-sequence model path: features, resampler, tree reader and watcher against the shared fixture.

landing/demo/action-fixture.json (from make_fixture.py) holds made-up poses with the numbers both this code and
the browser code (landing/demo/action-*.test.js) must give.
"""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import action_features as af
from action_model import ActionModel
from action_watch import ActionWatch

FIXTURE = json.loads((Path(__file__).resolve().parents[2] / "landing" / "demo" / "action-fixture.json").read_text(encoding="utf-8"))
SHIPPED = Path(__file__).resolve().parents[2] / "landing" / "demo" / "action-model.json"


def pose(packed) -> np.ndarray:
    """The fixture's [[x, y, visibility] per joint] -> (33, 3); None -> no person."""
    if packed is None:
        return af.NO_POSE
    full = np.zeros((33, 3))
    full[list(FIXTURE["joints"])] = packed
    return full


def tiny_model(**changes) -> dict:
    spec = {"format": "smartstore-action-trees", "version": 1, "classes": ["normal", "suspicious"],
            "objective": "binary:logistic", "base": [0.0], "features": {"version": 2, "count": 3, "window": 15, "step": 2},
            "trees": [{"g": 0, "f": [1, -1, -1], "t": [0.5, -2.0, 2.0], "l": [1, 0, 0], "r": [2, 0, 0]}]}
    return {**spec, **changes}


class FeatureTest(unittest.TestCase):
    def test_fixture_windows_give_the_fixture_features(self):
        for case in FIXTURE["windows"]:
            got = af.window_features(np.array([pose(p) for p in case["poses"]]), case["aspect"])
            if case["features"] is None:
                self.assertIsNone(got, case["name"])
            else:
                np.testing.assert_allclose(got, case["features"], atol=1e-9, err_msg=case["name"])

    def test_names_cover_every_feature(self):
        self.assertEqual(len(af.NAMES), af.COUNT)
        self.assertEqual(len(set(af.NAMES)), af.COUNT)

    def test_left_and_right_handed_movements_look_the_same(self):
        window = np.array([pose(p) for p in FIXTURE["windows"][0]["poses"]])
        np.testing.assert_allclose(af.window_features(af.mirror(window), 4 / 3), af.window_features(window, 4 / 3), atol=1e-9)

    def test_place_and_size_in_the_frame_do_not_matter(self):
        window = np.array([pose(p) for p in FIXTURE["windows"][0]["poses"]])
        moved = window.copy()
        moved[:, :, :2] = (window[:, :, :2] - 0.5) * 0.5 + (0.3, 0.6)
        np.testing.assert_allclose(af.window_features(moved, 4 / 3), af.window_features(window, 4 / 3), atol=1e-6)

    def test_hidden_torso_is_not_read(self):
        window = np.array([pose(p) for p in FIXTURE["windows"][0]["poses"]])
        window[:6, af.L_HIP, 2] = 0.1  # 9 of 15 frames left: below MIN_SEEN
        self.assertIsNone(af.window_features(window, 4 / 3))
        self.assertIsNone(af.window_features(np.array([af.NO_POSE] * af.WINDOW), 4 / 3))


class ResamplerTest(unittest.TestCase):
    def test_fixture_stream_gives_the_fixture_ticks(self):
        stream, sampler, restarts = FIXTURE["stream"], af.Resampler(), []
        for i, (frame, want) in enumerate(zip(stream["frames"], stream["ticks"])):
            got, restarted = sampler.add(frame["t"] / 1000, pose(frame["pose"]))
            if restarted:
                restarts.append(i)
            self.assertEqual(len(got), len(want), f"frame {i}")
            for tick, expected in zip(got, want):
                if expected is None:
                    self.assertTrue(np.isnan(tick[0, 0]))
                else:
                    np.testing.assert_allclose(tick[list(FIXTURE["joints"])], expected, atol=1e-9)
        self.assertEqual(restarts, stream["restarts"])

    def test_steady_ticks_from_a_slower_camera(self):
        sampler, ticks = af.Resampler(), 0
        for i in range(11):  # 5 frames per second for 2 s
            ticks += len(sampler.add(i * 0.2, pose(FIXTURE["windows"][2]["poses"][0]))[0])
        self.assertEqual(ticks, 21)  # 10 per second, both ends counted


class ModelTest(unittest.TestCase):
    def test_fixture_model_gives_the_fixture_chances(self):
        model = ActionModel(FIXTURE["model"])
        for case in FIXTURE["windows"]:
            if case["features"] is not None:
                np.testing.assert_allclose(model.predict_proba(np.array([case["features"]]))[0], case["probs"], atol=1e-6)

    def test_walks_left_below_the_threshold(self):
        model = ActionModel(tiny_model())
        low, high = model.predict_proba(np.array([[0, 0.49, 0], [0, 0.5, 0]]))
        self.assertAlmostEqual(low[1], 1 / (1 + np.exp(2)))
        self.assertAlmostEqual(high[1], 1 / (1 + np.exp(-2)))
        self.assertEqual(model.suspicion(np.array([0, 0.9, 0]))[1], None)  # two classes: no place named

    def test_many_classes_name_the_place(self):
        spec = tiny_model(classes=["normal", "pocket", "chest"], objective="multi:softprob", base=[0.0, 0.0, 0.0],
                          trees=[{"g": 2, "f": [-1], "t": [3.0], "l": [0], "r": [0]}])
        prob, place = ActionModel(spec).suspicion(np.zeros(3))
        self.assertEqual(place, "chest")
        self.assertAlmostEqual(prob, 1 - 1 / (2 + np.exp(3)))

    def test_bad_files_are_refused(self):
        looping = [{"g": 0, "f": [1, -1], "t": [0.5, 1.0], "l": [0, 0], "r": [1, 0]}]  # a child that is its own parent
        for bad in (tiny_model(format="something else"), tiny_model(version=2), tiny_model(trees=[]),
                    tiny_model(trees=looping), tiny_model(classes=["a", "b"]), tiny_model(base=[0.0, 0.0]),
                    tiny_model(trees=[{"g": 0, "f": [7, -1, -1], "t": [0.5, 0, 0], "l": [1, 0, 0], "r": [2, 0, 0]}]),
                    tiny_model(selftest={"x": [0, 0, 0], "p": [0.5, 0.5]})):
            with self.assertRaises((ValueError, KeyError)):
                ActionModel(bad)

    def test_shipped_model_fits_this_code(self):
        if not SHIPPED.exists():
            self.skipTest("no landing/demo/action-model.json")
        model = ActionModel.load(SHIPPED)  # runs its self-test
        self.assertEqual(model.features["version"], af.VERSION)
        self.assertEqual((model.count, model.features["window"], model.features["step"]), (af.COUNT, af.WINDOW, af.STEP))


class WatchTest(unittest.TestCase):
    def watcher(self, spec: dict, **settings) -> ActionWatch:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "actions.json"
            path.write_text(json.dumps(spec), encoding="utf-8")
            return ActionWatch(path, **settings)

    def test_fixture_frames_give_the_fixture_alerts(self):
        watch = self.watcher(FIXTURE["model"], aspect=FIXTURE["watch"]["aspect"])
        for i, (frame, want) in enumerate(zip(FIXTURE["watch"]["frames"], FIXTURE["watch"]["steps"])):
            hit = watch.add(1, frame["t"] / 1000, [tuple(p) for p in pose(frame["pose"])], tuple(frame["zones"]))
            prob = watch.prob(1)
            if want["prob"] is None:
                self.assertIsNone(prob, f"frame {i}")
            else:
                self.assertAlmostEqual(prob, want["prob"], places=6, msg=f"frame {i}")
            if want["fired"] is None:
                self.assertIsNone(hit, f"frame {i}")
            else:
                self.assertEqual(hit[0], want["fired"]["place"], f"frame {i}")
                self.assertAlmostEqual(hit[1], want["fired"]["prob"], places=6)

    def test_settings_come_from_the_model_file_unless_given(self):
        self.assertEqual((self.watcher(FIXTURE["model"]).min_prob, self.watcher(FIXTURE["model"]).hits), (0.6, 2))
        self.assertEqual(self.watcher(FIXTURE["model"], min_prob=0.9).min_prob, 0.9)

    def test_detect_takes_the_bar_measured_on_poses_read_in_boxes(self):
        alert = {**FIXTURE["model"]["alert"], "minProb": 0.83, "minProbFor": {"frame": 0.7, "boxes": 0.78}}
        self.assertEqual(self.watcher({**FIXTURE["model"], "alert": alert}).min_prob, 0.78)
        alert["minProbFor"] = {"frame": 0.7}  # a model taught on whole-frame poses only: the file's general bar
        self.assertEqual(self.watcher({**FIXTURE["model"], "alert": alert}).min_prob, 0.83)

    def test_model_for_other_features_is_refused(self):
        with self.assertRaises(ValueError):
            self.watcher(tiny_model())  # 3 features, this code computes af.COUNT

    def test_forgets_people_who_left(self):
        watch = self.watcher(FIXTURE["model"])
        watch.add(1, 0.0, None)
        watch.add(2, 9.0, None)
        watch.forget(12.0, keep_s=10.0)
        self.assertEqual(list(watch.people), [2])


if __name__ == "__main__":
    unittest.main()
