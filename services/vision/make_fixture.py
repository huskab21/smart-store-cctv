"""Write landing/demo/action-fixture.json: made-up poses with the numbers the Python and the browser code must
both give for them (window features, the resampled stream, a small tree model's chances and its alerts).

Run it after changing action_features.py, action_model.py or action_watch.py:

    .venv/bin/python make_fixture.py

test_action_model.py and landing/demo/action-*.test.js then check both sides against the new file.
Needs xgboost (requirements-train.txt). No real footage is involved: the skeletons are drawn by formula.
"""

import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np
from xgboost import XGBClassifier

import action_features as af
from action_watch import ActionWatch
from train import export_model, write_model

OUT = Path(__file__).resolve().parents[2] / "landing" / "demo" / "action-fixture.json"
SIDE = {"left": (af.L_SHOULDER, af.L_ELBOW, af.L_WRIST, af.L_HIP, 1), "right": (af.R_SHOULDER, af.R_ELBOW, af.R_WRIST, af.R_HIP, -1)}


def skeleton(move: str, phase: float, hand: str, rng: np.random.Generator, x0: float = 0.5, size: float = 1.0) -> np.ndarray:
    """A standing person as (33, 3). move: idle | browse (hand to the shelf and back) | hide (shelf, then pocket)."""
    pose = np.zeros((33, 3))
    pose[:, 2] = 0.0
    points = {af.NOSE: (0.0, -0.33), af.L_SHOULDER: (0.05, -0.25), af.R_SHOULDER: (-0.05, -0.25),
              af.L_HIP: (0.04, 0.0), af.R_HIP: (-0.04, 0.0)}
    for side in ("left", "right"):
        shoulder, elbow, wrist, hip, sign = SIDE[side]
        hanging = (sign * 0.07, 0.02)
        shelf = (sign * 0.24, -0.16)
        pocket = (sign * 0.045, 0.035)
        if side != hand or move == "idle":
            target = hanging
        elif move == "browse":
            target = tuple(h + (s - h) * math.sin(math.pi * phase) for h, s in zip(hanging, shelf))
        else:  # hide: out to the shelf, back into the pocket, stay there
            k = min(phase / 0.35, 1.0)
            back = min(max((phase - 0.35) / 0.3, 0.0), 1.0)
            reach = tuple(h + (s - h) * math.sin(math.pi * k / 2) for h, s in zip(hanging, shelf))
            target = tuple(r + (p - r) * back for r, p in zip(reach, pocket))
        points[wrist] = target
        points[elbow] = ((points[shoulder][0] + target[0]) / 2 + sign * 0.03, (points[shoulder][1] + target[1]) / 2 + 0.02)
    for joint, (x, y) in points.items():
        pose[joint] = (x0 + x * size, 0.62 + y * size, 0.95)
    if move == "hide" and phase > 0.6:
        pose[SIDE[hand][2], 2] = 0.3  # a hand in a pocket is hidden
    pose[:, :2] += rng.normal(0, 0.003, (33, 2))
    return np.round(pose, 4)


def packed(pose: np.ndarray | None) -> list | None:
    """The joints the features read, as [[x, y, visibility], ...]; None for "no person"."""
    return None if pose is None or np.isnan(pose[0, 0]) else [[float(v) for v in pose[j]] for j in af.JOINTS]


def numbers(values) -> list:
    return [float(f"{v:.12g}") for v in values]


def window(move: str, hand: str, rng: np.random.Generator, missing: tuple[int, ...] = (), dim: tuple[int, ...] = (), **shape) -> list:
    poses = [skeleton(move, i / (af.WINDOW - 1), hand, rng, **shape) for i in range(af.WINDOW)]
    for i in dim:
        poses[i][af.L_HIP, 2] = 0.2  # torso not really visible in this frame
    return [None if i in missing else p for i, p in enumerate(poses)]


def features_of(poses: list, aspect: float) -> np.ndarray | None:
    return af.window_features(np.array([af.NO_POSE if p is None else p for p in poses]), aspect)


def main() -> int:
    rng = np.random.default_rng(7)
    cases = [("hide with the left hand", window("hide", "left", rng), 4 / 3),
             ("hide with the right hand", window("hide", "right", rng), 4 / 3),
             ("idle", window("idle", "left", rng), 16 / 9),
             ("browse, some frames lost", window("browse", "right", rng, missing=(2, 3, 9), dim=(6,)), 16 / 9),
             ("too many frames lost", window("browse", "left", rng, missing=(0, 1, 4, 5, 8, 12)), 4 / 3),
             ("small person in a portrait frame", window("hide", "left", rng, x0=0.3, size=0.45), 9 / 16)]
    windows = []
    for name, poses, aspect in cases:
        found = features_of(poses, aspect)
        windows.append({"name": name, "aspect": aspect, "poses": [packed(p) for p in poses],
                        "features": None if found is None else numbers(found)})

    # A small model that tells hiding from the rest, trained on made-up windows.
    x, y = [], []
    for _ in range(150):
        for move in ("hide", "browse", "idle"):
            hand = "left" if rng.random() < 0.5 else "right"
            x.append(features_of(window(move, hand, rng), 4 / 3))
            y.append(move == "hide")
    x = np.array(x, dtype=np.float32)
    trees = XGBClassifier(n_estimators=30, max_depth=3, learning_rate=0.3, n_jobs=1, random_state=0).fit(x, np.array(y))
    model = export_model(trees.get_booster(), ["normal", "suspicious"], x, {"minProb": 0.6, "hits": 2, "cooldownS": 1.0},
                         {"date": "fixture", "clips": 0, "windows": len(x), "labels": {}, "datasets": ["made-up skeletons"]}, {})
    usable = [w for w in windows if w["features"] is not None]
    probs = trees.predict_proba(np.array([w["features"] for w in usable], dtype=np.float32))
    for w, p in zip(usable, probs):
        w["probs"] = numbers(p)

    # Poses arriving at an uneven frame rate, with a lost frame and a pause: what the resampler must give.
    stream, t = [], 0
    for i in range(40):
        t += int(rng.integers(28, 41)) + (700 if i == 25 else 0)
        stream.append((t, None if i in (7, 8, 30) else skeleton("browse", (i % 20) / 19, "left", rng)))
    sampler, ticks, restarts = af.Resampler(), [], []
    for i, (at, pose) in enumerate(stream):
        out, restarted = sampler.add(at / 1000, af.NO_POSE if pose is None else pose)
        if restarted:
            restarts.append(i)
        ticks.append([None if p is None else [numbers(joint) for joint in p] for p in map(packed, out)])

    # A person who hides something twice, frame by frame through the watcher.
    with tempfile.TemporaryDirectory() as folder:
        write_model(model, Path(folder) / "actions.json")
        watch = ActionWatch(Path(folder) / "actions.json", aspect=4 / 3)
    plan = [("idle", 2.5), ("hide", 2.5), ("idle", 2.0), ("hide", 2.5), ("browse", 2.0), ("idle", 1.0)]
    frames, steps, t = [], [], 0
    for move, seconds in plan:
        count = int(seconds * 15)
        for i in range(count):
            t += int(rng.integers(55, 80))
            phase = i / (count - 1)
            pose = skeleton(move, phase, "right", rng)
            zones = ["none", "pocket" if move == "hide" and phase > 0.6 else "none"]
            hit = watch.add(1, t / 1000, [tuple(p) for p in pose], tuple(zones))
            frames.append({"t": t, "pose": packed(pose), "zones": zones})
            prob = watch.prob(1)
            steps.append({"prob": None if prob is None else float(f"{prob:.10g}"),
                          "fired": None if hit is None else {"place": hit[0], "prob": float(f"{hit[1]:.10g}")}})
    fired = sum(1 for s in steps if s["fired"])
    if fired < 2:
        print(f"fixture is too weak: only {fired} alerts", file=sys.stderr)
        return 1

    fixture = {"about": "Made by services/vision/make_fixture.py. Made-up skeletons, no real footage.",
               "joints": list(af.JOINTS), "windows": windows, "model": model,
               "stream": {"frames": [{"t": at, "pose": packed(pose)} for at, pose in stream], "ticks": ticks, "restarts": restarts},
               "watch": {"aspect": 4 / 3, "frames": frames, "steps": steps}}
    OUT.write_text(json.dumps(fixture, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"saved {OUT} ({OUT.stat().st_size // 1024} KB): {len(windows)} windows, {sum(len(t) for t in ticks)} ticks, "
          f"{len(frames)} watch frames, {fired} alerts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
