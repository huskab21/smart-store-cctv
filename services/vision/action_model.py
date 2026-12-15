"""The action model: boosted trees kept as plain JSON (actions.json) and read with numpy alone.

train.py writes the file and landing/demo/action-model.js reads the same file in the browser. It is data, not a
pickle: loading one cannot run code, and the runtime needs neither xgboost nor scikit-learn.

    {"format": "smartstore-action-trees", "version": 1, "classes": ["normal", "suspicious"],
     "objective": "binary:logistic", "base": [-0.4], "features": {"version": 2, "count": 118, "window": 15, ...},
     "trees": [{"g": 0, "f": [3, -1, -1], "t": [0.25, -0.1, 0.2], "l": [1, 0, 0], "r": [2, 0, 0]}, ...],
     "alert": {"minProb": 0.8, "minProbFor": {"frame": 0.7, "boxes": 0.8}, "hits": 3, "cooldownS": 5},
     "selftest": {"x": [...], "p": [...]}}

"minProbFor" is the alert bar per way of reading poses (train.py SOURCES): the browser takes "frame", detect.py
"boxes"; "minProb" is the higher of them, for a reader that knows neither.

One tree: node i is a leaf when f[i] is -1 and then t[i] is its value; else go to l[i] when feature f[i] < t[i],
to r[i] otherwise. Numbers are compared as 32-bit floats, like XGBoost does. "g" is the tree's class group.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

FORMAT = "smartstore-action-trees"
VERSION = 1
OBJECTIVES = ("binary:logistic", "multi:softprob")


class ActionModel:
    def __init__(self, spec: dict):
        if spec.get("format") != FORMAT or spec.get("version") != VERSION:
            raise ValueError(f"not an action model (format {spec.get('format')!r}, version {spec.get('version')!r})")
        self.classes = [str(c) for c in spec["classes"]]
        self.objective = spec["objective"]
        self.features = dict(spec["features"])
        self.alert = dict(spec.get("alert", {}))
        self.count = int(self.features["count"])
        if self.objective not in OBJECTIVES or "normal" not in self.classes or len(self.classes) < 2:
            raise ValueError("action model needs a known objective and a 'normal' class")
        groups = 1 if self.objective == "binary:logistic" else len(self.classes)
        if (self.objective == "binary:logistic") != (len(self.classes) == 2) or len(spec["base"]) != groups:
            raise ValueError("action model: classes, objective and base do not fit together")
        trees = spec["trees"]
        if not trees:
            raise ValueError("action model has no trees")
        size = max(len(tree["f"]) for tree in trees)
        self._feature = np.full((len(trees), size), -1, dtype=np.int64)
        self._value = np.zeros((len(trees), size), dtype=np.float32)
        self._left = np.zeros((len(trees), size), dtype=np.int64)
        self._right = np.zeros((len(trees), size), dtype=np.int64)
        self._group = np.array([int(tree.get("g", 0)) for tree in trees])
        if self._group.min() < 0 or self._group.max() >= groups:
            raise ValueError("action model: tree group out of range")
        for row, tree in enumerate(trees):
            f, t, left, right = (np.asarray(tree[key]) for key in ("f", "t", "l", "r"))
            n = len(f)
            if n == 0 or not len(t) == len(left) == len(right) == n:
                raise ValueError(f"action model: tree {row} has uneven arrays")
            split = f >= 0
            ids = np.arange(n)
            # Children always come after their parent, so a walk down the tree must end.
            if (f >= self.count).any() or (split & ((left <= ids) | (right <= ids) | (left >= n) | (right >= n))).any():
                raise ValueError(f"action model: tree {row} is broken")
            self._feature[row, :n], self._value[row, :n] = f, t
            self._left[row, :n], self._right[row, :n] = np.where(split, left, 0), np.where(split, right, 0)
        self._base = np.asarray(spec["base"], dtype=np.float64)
        self._normal = self.classes.index("normal")
        test = spec.get("selftest")
        if test and not np.allclose(self.predict_proba(np.asarray(test["x"])[None])[0], test["p"], atol=1e-4):
            raise ValueError("action model failed its self-test: the file and this reader disagree")

    @classmethod
    def load(cls, path: Path | str) -> "ActionModel":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def margins(self, x: np.ndarray) -> np.ndarray:
        """(samples, features) -> (samples, groups): the summed leaf values before the logistic."""
        x = np.asarray(x, dtype=np.float32)
        if x.ndim != 2 or x.shape[1] != self.count:
            raise ValueError(f"expected {self.count} features per sample, got shape {x.shape}")
        rows = np.arange(len(self._feature))
        node = np.zeros((len(x), len(rows)), dtype=np.int64)
        while True:
            feature = self._feature[rows, node]
            split = feature >= 0
            if not split.any():
                break
            goes_left = np.take_along_axis(x, np.maximum(feature, 0), axis=1) < self._value[rows, node]
            node = np.where(split, np.where(goes_left, self._left[rows, node], self._right[rows, node]), node)
        leaves = self._value[rows, node].astype(np.float64)
        return self._base + np.stack([leaves[:, self._group == g].sum(axis=1) for g in range(len(self._base))], axis=1)

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        """(samples, features) -> (samples, classes), in the order of self.classes."""
        margins = self.margins(x)
        if self.objective == "binary:logistic":
            positive = 1 / (1 + np.exp(-margins[:, 0]))
            return np.stack([1 - positive, positive], axis=1)
        shifted = np.exp(margins - margins.max(axis=1, keepdims=True))
        return shifted / shifted.sum(axis=1, keepdims=True)

    def suspicion(self, features: np.ndarray) -> tuple[float, str | None]:
        """One sample -> (chance it is not normal, the hiding place the model names or None).

        A two-class model only says "suspicious"; where the hand went then comes from the body zones in rules.py.
        """
        probs = self.predict_proba(np.asarray(features)[None])[0]
        if len(self.classes) == 2:
            return float(1 - probs[self._normal]), None
        best = max((i for i in range(len(self.classes)) if i != self._normal), key=lambda i: probs[i])
        return float(1 - probs[self._normal]), self.classes[best]
