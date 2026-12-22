"""Live use of the action classifier from train.py inside detect.py.

Two kinds of model file:
  actions.json   boosted trees as plain JSON (action_model.py) on the features of action_features.py. The file
                 carries its own alert settings (minProb, hits, cooldown), chosen by train.py on unseen clips.
                 The bar depends on how poses are read: detect.py reads them inside the detector's boxes, so
                 minProbFor.boxes wins over minProb when the file has it (the browser takes minProbFor.frame).
  *.joblib       the first trainer's RandomForest on 1 s windows (actions.py). Still works, needs scikit-learn.

Per tracked person: keep the last window of poses, turn it into features and ask the model. An alert needs `hits`
windows in a row above `min_prob`, then that person is quiet for `cooldown_s`.
Keep the JSON path in step with landing/demo/action-watch.js: same windows, same alert rule.
"""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import action_features as af
from actions import WINDOW_S, window_features

NO_POSE = np.full((33, 2), np.nan, dtype=np.float32)
MIN_FRAMES = 3  # .joblib models: fewer poses than this in a window says nothing about movement
HIDE_PLACES = ("bag", "pocket", "chest")  # same order as classify_zone in rules.py
PLACE_KEEP_S = 2.0  # a hand seen in a pocket / chest / bag zone this recently names the place of a model alert


@dataclass
class _Person:
    resampler: af.Resampler = field(default_factory=af.Resampler)
    poses: list = field(default_factory=list)
    since: int = 0  # ticks since the model was last asked
    streak: int = 0
    fired_at: float = -1e9
    prob: float | None = None  # the model's latest chance of "not normal"; None while it cannot tell
    place: str | None = None
    place_at: float = -1e9
    seen_at: float = 0.0


class ActionWatch:
    def __init__(self, model_path: Path, min_prob: float | None = None, hits: int | None = None,
                 cooldown_s: float | None = None, aspect: float = 1.0, poses: str = "boxes"):
        # poses: how the caller reads poses (train.py SOURCES), picks its alert bar from the model file
        self.aspect = aspect  # frame width / height; detect.py sets it once the first frame is read
        self.people: dict[int, dict | _Person] = {}
        if Path(model_path).suffix == ".json":
            from action_model import ActionModel

            self.trees = ActionModel.load(model_path)
            saved, want = self.trees.features, {"version": af.VERSION, "count": af.COUNT, "window": af.WINDOW, "step": af.STEP}
            if any(saved.get(key) != value for key, value in want.items()):
                raise ValueError(f"model was trained on other features ({saved}) than this code computes ({want})")
            alert = self.trees.alert
            mine = (alert.get("minProbFor") or {}).get(poses, alert.get("minProb", 0.8))
            self.min_prob = float(mine) if min_prob is None else min_prob
            self.hits = int(alert.get("hits", 3)) if hits is None else hits
            self.cooldown_s = float(alert.get("cooldownS", 5.0)) if cooldown_s is None else cooldown_s
            return
        import joblib  # only needed for the first trainer's models

        self.trees = None
        self.model = joblib.load(model_path)
        self.classes = [str(c) for c in self.model.classes_]
        if len(self.classes) < 2 or all(c == "normal" for c in self.classes):
            raise ValueError(f"model has no hiding labels: {self.classes}")
        self.min_prob = 0.7 if min_prob is None else min_prob
        self.hits = 2 if hits is None else hits
        self.cooldown_s = 5.0 if cooldown_s is None else cooldown_s

    def add(self, track: int, t: float, landmarks, zones: tuple[str, ...] = ()) -> tuple[str | None, float] | None:
        """Feed one pose (detect.py's landmarks or None) and the zones the hands are in.

        Returns (place, probability) when it is time to alert. A two-class model does not name the place: it is
        then the pocket / chest / bag zone a hand was last seen in, or None.
        """
        if self.trees is None:
            return self._add_forest(track, t, landmarks)
        me = self.people.setdefault(track, _Person())
        me.seen_at = t
        seen = next((place for place in HIDE_PLACES if place in zones), None)
        if seen:
            me.place, me.place_at = seen, t
        poses, restarted = me.resampler.add(t, af.as_pose(landmarks))
        if restarted:
            me.poses, me.since, me.streak, me.prob = [], 0, 0, None
        fired = None
        for pose in poses:
            me.poses = me.poses[-(af.WINDOW - 1):] + [pose]
            me.since += 1
            if len(me.poses) < af.WINDOW or me.since < af.STEP:
                continue
            me.since = 0
            features = af.window_features(np.array(me.poses), self.aspect)
            if features is None:
                me.streak, me.prob = 0, None
                continue
            me.prob, named = self.trees.suspicion(features)
            me.streak = me.streak + 1 if me.prob >= self.min_prob else 0
            if me.streak >= self.hits and t - me.fired_at >= self.cooldown_s:
                fired = (named or (me.place if t - me.place_at <= PLACE_KEEP_S else None), me.prob)
                me.fired_at, me.streak = t, 0
        return fired

    def prob(self, track: int) -> float | None:
        """The model's latest chance that this person is not acting normally, for the --show label."""
        me = self.people.get(track)
        return me.prob if isinstance(me, _Person) else None

    def _add_forest(self, track: int, t: float, landmarks) -> tuple[str, float] | None:
        me = self.people.setdefault(track, {"poses": [], "streak": 0, "place": None, "alerted": -1e9})
        pose = np.array([(x, y) for x, y, *_ in landmarks], dtype=np.float32) if landmarks else NO_POSE
        me["poses"] = [(s, p) for s, p in me["poses"] if s > t - WINDOW_S] + [(t, pose)]
        if len(me["poses"]) < MIN_FRAMES:
            return None
        features = window_features(np.array([p for _, p in me["poses"]]))
        if features is None:
            me["streak"] = 0
            return None
        probs = self.model.predict_proba(features[None])[0]
        place, prob = max(((c, float(p)) for c, p in zip(self.classes, probs) if c != "normal"), key=lambda cp: cp[1])
        if prob < self.min_prob:
            me["streak"], me["place"] = 0, None
            return None
        me["streak"] = me["streak"] + 1 if place == me["place"] else 1
        me["place"] = place
        if me["streak"] >= self.hits and t - me["alerted"] >= self.cooldown_s:
            me["alerted"], me["streak"] = t, 0
            return place, prob
        return None

    def forget(self, t: float, keep_s: float = 10.0) -> None:
        def last_seen(me) -> float:
            if isinstance(me, _Person):
                return me.seen_at
            return me["poses"][-1][0] if me["poses"] else -1e9

        self.people = {k: v for k, v in self.people.items() if t - last_seen(v) <= keep_s}
