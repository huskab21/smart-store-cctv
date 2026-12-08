"""Pose-sequence features for the action classifier (pocket / chest / bag / normal). Pure numpy, no models.

Poses are MediaPipe's 33 landmarks as (x, y) in 0..1 image coords, NaN when no person was found.
"""

import numpy as np

FPS = 10  # poses sampled per second of clip
WINDOW_S = 1.0  # one sample = this many seconds of movement
STEP_S = 0.25
ACTIONS = ("pocket", "chest", "bag", "normal")
NORMAL_GAP_S = 1.0  # unlabelled time this far from any event counts as normal

NOSE, L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST, L_HIP, R_HIP = 0, 11, 12, 15, 16, 23, 24
JOINTS = [NOSE, 11, 12, 13, 14, 15, 16, 23, 24]  # upper body: hiding happens with the hands near the torso


def normalise(pose: np.ndarray) -> np.ndarray:
    """Joints relative to the hip centre, in torso lengths, so distance from the camera does not matter."""
    hips = pose[[L_HIP, R_HIP]].mean(axis=0)
    shoulders = pose[[L_SHOULDER, R_SHOULDER]].mean(axis=0)
    torso = max(float(np.linalg.norm(shoulders - hips)), 1e-3)
    return (pose[JOINTS] - hips) / torso


def window_features(poses: np.ndarray) -> np.ndarray | None:
    """One window (frames, 33, 2) -> flat feature vector, or None when the person is missing too often."""
    seen = ~np.isnan(poses[:, L_HIP, 0])
    if seen.mean() < 0.7:
        return None
    joints = np.array([normalise(p) for p in poses[seen]])
    wrists = joints[:, [JOINTS.index(L_WRIST), JOINTS.index(R_WRIST)]]
    moves = np.diff(wrists, axis=0)
    return np.concatenate([joints.mean(0).ravel(), joints.std(0).ravel(), joints[-1].ravel() - joints[0].ravel(),
                           np.abs(moves).sum(0).ravel()])


def window_label(start_s: float, events: list[tuple[float, float, str]]) -> str | None:
    """Label of the window starting at start_s: the event its centre falls in, normal far from events, else None."""
    centre = start_s + WINDOW_S / 2
    for begin, end, label in events:
        if begin <= centre <= end:
            return label if label in ACTIONS else None
    if all(centre < begin - NORMAL_GAP_S or centre > end + NORMAL_GAP_S for begin, end, _ in events):
        return "normal"
    return None


def clip_samples(poses: np.ndarray, events: list[tuple[float, float, str]]) -> tuple[list[np.ndarray], list[str]]:
    """Slide a window over one clip's poses (frames at FPS) and return features with labels."""
    size, step = int(WINDOW_S * FPS), int(STEP_S * FPS) or 1
    features, labels = [], []
    for first in range(0, len(poses) - size + 1, step):
        label = window_label(first / FPS, events)
        vector = window_features(poses[first:first + size]) if label else None
        if vector is not None:
            features.append(vector)
            labels.append(label)
    return features, labels
