"""Pose-sequence features, version 2, for the tree model in actions.json. Pure numpy, no models.

One sample is WINDOW frames of one person's pose at FPS frames per second. A pose is MediaPipe's 33 landmarks as
(x, y, visibility) with x and y in 0..1 of the frame; an all-NaN pose means the person was not found. Everything is
measured from the hip centre in torso lengths after scaling x by the frame's aspect, so the place in the frame, the
distance from the camera and the frame's shape do not matter. The busier hand is always described first (the
window is mirrored when that is the right hand), so left- and right-handed movements look the same.

Keep in step with landing/demo/action-features.js: same joints, same order, same numbers
(landing/demo/action-fixture.json holds poses with the features both sides must give).
"""

from __future__ import annotations

import math

import numpy as np

VERSION = 2
FPS = 10  # poses per second the model was trained on
WINDOW = 15  # frames in one sample: 1.5 s of movement
STEP = 2  # frames between two samples
MIN_SEEN = 0.7  # share of the window's frames that must show the torso
MIN_VISIBILITY = 0.5  # same bar as rules.py for "this joint is really there"
MIN_TORSO = 0.02  # torso shorter than this share of the frame height is too small to read
CLIP = 6.0  # torso lengths; a collapsed torso must not blow the numbers up
MAX_GAP_S = 0.5  # poses further apart than this are not joined into one movement
NEAR_HIP, BY_HIP, NEAR_CHEST = 0.35, 0.6, 0.45  # torso lengths: wrist "at the pocket", "by the hip", "at the chest"

NOSE, L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST, L_HIP, R_HIP = 0, 11, 12, 13, 14, 15, 16, 23, 24
JOINTS = (NOSE, L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST, L_HIP, R_HIP)
_NAMES = ("nose", "l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist", "r_wrist", "l_hip", "r_hip")
TORSO = (L_SHOULDER, R_SHOULDER, L_HIP, R_HIP)
SEEN_JOINTS = (L_ELBOW, R_ELBOW, L_WRIST, R_WRIST)  # a hand going into a pocket or under a coat gets hidden
MIRROR = ((1, 4), (2, 5), (3, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16), (17, 18), (19, 20), (21, 22),
          (23, 24), (25, 26), (27, 28), (29, 30), (31, 32))

_J = {joint: slot for slot, joint in enumerate(JOINTS)}
FRAME_NAMES = ([f"{name}_{axis}" for name in _NAMES for axis in "xy"]
               + ["l_elbow_seen", "r_elbow_seen", "l_wrist_seen", "r_wrist_seen"]
               + ["l_wrist_to_hip", "r_wrist_to_hip", "l_wrist_to_chest", "r_wrist_to_chest", "wrist_to_wrist",
                  "l_elbow_angle", "r_elbow_angle"])
COORDS = 2 * len(JOINTS)  # the first COORDS frame values are joint positions
_SEEN = COORDS  # then how visible the elbows and wrists are
_DERIVED = COORDS + len(SEEN_JOINTS)  # then distances and angles
_WRIST_X = (2 * _J[L_WRIST], 2 * _J[R_WRIST])
_HAND_NAMES = ("at_pocket_share", "by_hip_share", "at_chest_share", "hidden_share", "below_hip_share", "reach_at",
               "hide_at", "hide_after_reach", "reach_minus_hide", "to_hip_change", "to_chest_change", "seen_change")
NAMES = ([f"mean_{n}" for n in FRAME_NAMES] + [f"std_{n}" for n in FRAME_NAMES]
         + [f"move_{n}" for n in FRAME_NAMES[:COORDS]]
         + [f"min_{n}" for n in FRAME_NAMES[COORDS:]] + [f"max_{n}" for n in FRAME_NAMES[COORDS:]]
         + ["l_wrist_path_x", "l_wrist_path_y", "r_wrist_path_x", "r_wrist_path_y", "l_wrist_jump", "r_wrist_jump",
            "body_travel", "seen_share"]
         + [f"{hand}_{n}" for hand in "lr" for n in _HAND_NAMES]
         + [f"move_{n}" for n in FRAME_NAMES[_DERIVED:]])
COUNT = len(NAMES)

NO_POSE = np.full((33, 3), np.nan)


def _mirror_plan() -> tuple[np.ndarray, np.ndarray]:
    """Where each frame value comes from, and its sign, when left and right swap."""
    other = {name: ("r_" + name[2:] if name.startswith("l_") else "l_" + name[2:] if name.startswith("r_") else name)
             for name in FRAME_NAMES}
    source = np.array([FRAME_NAMES.index(other[name]) for name in FRAME_NAMES])
    sign = np.array([-1.0 if i < COORDS and i % 2 == 0 else 1.0 for i in range(len(FRAME_NAMES))])
    return source, sign


_MIRROR_FROM, _MIRROR_SIGN = _mirror_plan()


def as_pose(landmarks) -> np.ndarray:
    """detect.py's [(x, y, visibility), ...] or None -> (33, 3), all NaN when there is no person."""
    return NO_POSE if not landmarks else np.array([(x, y, v) for x, y, v, *_ in landmarks], dtype=np.float64)


def mirror(poses: np.ndarray) -> np.ndarray:
    """The same movement seen in a mirror: left and right swap. window_features gives the same numbers for both."""
    out = poses.copy()
    out[..., 0] = 1 - out[..., 0]
    for left, right in MIRROR:
        out[..., [left, right], :] = out[..., [right, left], :]
    return out


def _angle(a: np.ndarray, b: np.ndarray) -> float:
    """Angle between two vectors as a share of a half turn, 0 when either has no length."""
    size = math.hypot(a[0], a[1]) * math.hypot(b[0], b[1])
    if size < 1e-9:
        return 0.0
    return math.acos(max(-1.0, min(1.0, float(a[0] * b[0] + a[1] * b[1]) / size))) / math.pi


def frame_values(pose: np.ndarray, aspect: float = 1.0) -> tuple[np.ndarray, np.ndarray, float] | None:
    """One pose -> (the FRAME_NAMES numbers, hip centre, torso length), or None when the torso is not visible."""
    torso_points = pose[list(TORSO)]
    if np.isnan(torso_points).any() or (torso_points[:, 2] < MIN_VISIBILITY).any():
        return None
    xy = pose[:, :2] * (aspect, 1.0)
    hips = (xy[L_HIP] + xy[R_HIP]) / 2
    shoulders = (xy[L_SHOULDER] + xy[R_SHOULDER]) / 2
    torso = math.hypot(*(shoulders - hips))
    if torso < MIN_TORSO:
        return None
    rel = np.clip((xy[list(JOINTS)] - hips) / torso, -CLIP, CLIP)
    chest = (rel[_J[L_SHOULDER]] + rel[_J[R_SHOULDER]]) / 2 * 0.6
    lw, rw = rel[_J[L_WRIST]], rel[_J[R_WRIST]]
    le, re = rel[_J[L_ELBOW]], rel[_J[R_ELBOW]]
    derived = (math.hypot(*(lw - rel[_J[L_HIP]])), math.hypot(*(rw - rel[_J[R_HIP]])),
               math.hypot(*(lw - chest)), math.hypot(*(rw - chest)), math.hypot(*(lw - rw)),
               _angle(rel[_J[L_SHOULDER]] - le, lw - le), _angle(rel[_J[R_SHOULDER]] - re, rw - re))
    return np.concatenate([rel.ravel(), pose[list(SEEN_JOINTS), 2], derived]), hips, torso


def _hand(values: np.ndarray, hand: int) -> list[float]:
    """How one hand moved between shelf and body: where it stayed, and whether hiding came after reaching."""
    n, half = len(values), len(values) // 2
    to_hip, to_chest = values[:, _DERIVED + hand], values[:, _DERIVED + 2 + hand]
    seen, below = values[:, _SEEN + 2 + hand], values[:, _WRIST_X[hand] + 1]
    reach_at, hide_at = int(np.argmax(to_chest)), int(np.argmin(to_hip))
    return [float(np.mean(to_hip < NEAR_HIP)), float(np.mean(to_hip < BY_HIP)), float(np.mean(to_chest < NEAR_CHEST)),
            float(np.mean(seen < MIN_VISIBILITY)), float(np.mean(below > 0)), reach_at / n, hide_at / n,
            (hide_at - reach_at) / n, float(to_chest.max() - to_hip.min()),
            float(to_hip[half:].mean() - to_hip[:half].mean()), float(to_chest[half:].mean() - to_chest[:half].mean()),
            float(seen[half:].mean() - seen[:half].mean())]


def window_features(poses: np.ndarray, aspect: float = 1.0) -> np.ndarray | None:
    """(frames, 33, 3) -> COUNT numbers, or None when the torso is hidden in too many frames."""
    frames = [f for f in (frame_values(np.asarray(p, dtype=np.float64), aspect) for p in poses) if f is not None]
    if not len(poses) or len(frames) < MIN_SEEN * len(poses) or len(frames) < 2:
        return None
    values = np.array([f[0] for f in frames])
    hips = np.array([f[1] for f in frames])
    torso = float(np.mean([f[2] for f in frames]))
    left, right = _WRIST_X
    steps = np.abs(np.diff(values[:, [left, left + 1, right, right + 1]], axis=0)).sum(0)
    if steps[2] + steps[3] > steps[0] + steps[1]:  # the right hand is the busier one: describe the mirror image
        values = values[:, _MIRROR_FROM] * _MIRROR_SIGN
    moves = np.diff(values[:, [left, left + 1, right, right + 1]], axis=0)
    jumps = (np.hypot(moves[:, 0], moves[:, 1]).max(), np.hypot(moves[:, 2], moves[:, 3]).max())
    travel = float(np.hypot(*np.diff(hips, axis=0).T).sum()) / torso
    return np.concatenate([values.mean(0), values.std(0), values[-1, :COORDS] - values[0, :COORDS],
                           values[:, COORDS:].min(0), values[:, COORDS:].max(0),
                           np.abs(moves).sum(0), jumps, (travel, len(frames) / len(poses)),
                           _hand(values, 0), _hand(values, 1), values[-1, _DERIVED:] - values[0, _DERIVED:]])


class Resampler:
    """Poses arriving at any frame rate -> a steady FPS stream, by blending the two poses around each tick."""

    def __init__(self) -> None:
        self.start = 0.0
        self.count = 0  # ticks given out since start
        self.last: tuple[float, np.ndarray] | None = None

    def add(self, t: float, pose: np.ndarray) -> tuple[list[np.ndarray], bool]:
        """Feed the pose seen at t seconds. Returns (poses for the ticks reached, True when the stream started over)."""
        if self.last is not None and t <= self.last[0]:
            return [], False
        if self.last is None or t - self.last[0] > MAX_GAP_S:
            self.start, self.count, self.last = t, 1, (t, pose)
            return [pose], True
        before_t, before = self.last
        out = []
        while (tick := self.start + self.count / FPS) <= t + 1e-9:  # the slack keeps Python and the browser in step
            share = (tick - before_t) / (t - before_t)
            if np.isnan(before[0, 0]) or np.isnan(pose[0, 0]):
                out.append(pose if share >= 0.5 else before)  # nothing to blend with: take the nearer one
            else:
                out.append(before + (pose - before) * share)
            self.count += 1
        self.last = (t, pose)
        return out, False
