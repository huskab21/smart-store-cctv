"""Train the action classifier from labelled clips.

  .venv/bin/python train.py                     # reads ../../data/labels.csv and ../../data/samples/
  .venv/bin/python train.py --redo-poses        # re-extract poses after changing the pose model

Poses are cached in data/out/poses/, the model goes to data/models/actions.joblib.
"""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path
from urllib.request import urlretrieve

import cv2
import joblib
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.model_selection import LeaveOneGroupOut, cross_val_predict

from actions import FPS, clip_samples

DATA = Path(__file__).resolve().parents[2] / "data"
POSE_MODEL = Path(__file__).parent / "models" / "pose_landmarker_lite.task"
# Same model as the browser demo (landing/demo/vision.js), so features match there.
POSE_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/"
            "pose_landmarker_lite.task")


def read_labels(path: Path) -> dict[str, list[tuple[float, float, str]]]:
    events: dict[str, list[tuple[float, float, str]]] = {}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            events.setdefault(row["file"], []).append((float(row["start_s"]), float(row["end_s"]), row["label"].strip()))
    return events


def extract_poses(clip: Path) -> np.ndarray:
    """(frames, 33, 2) at FPS frames per second; NaN where no person was found.

    shortcut: one person per frame (the most prominent), upgrade to tracked people when clips have crowds.
    """
    if not POSE_MODEL.exists():
        POSE_MODEL.parent.mkdir(exist_ok=True)
        urlretrieve(POSE_URL, POSE_MODEL)
    options = vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(POSE_MODEL)),
                                           running_mode=vision.RunningMode.VIDEO, num_poses=1)
    video = cv2.VideoCapture(str(clip))
    clip_fps = video.get(cv2.CAP_PROP_FPS) or 25
    poses, index, next_s = [], 0, 0.0
    with vision.PoseLandmarker.create_from_options(options) as landmarker:
        while True:
            ok, frame = video.read()
            if not ok:
                break
            seconds = index / clip_fps
            index += 1
            if seconds < next_s:
                continue
            next_s += 1 / FPS
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            found = landmarker.detect_for_video(image, int(seconds * 1000)).pose_landmarks
            poses.append([[p.x, p.y] for p in found[0]] if found else np.full((33, 2), np.nan))
    video.release()
    return np.array(poses, dtype=np.float32)


def load_poses(clip: Path, redo: bool) -> np.ndarray:
    cache = DATA / "out" / "poses" / f"{clip.stem}.npy"
    if cache.exists() and not redo:
        return np.load(cache)
    poses = extract_poses(clip)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, poses)
    return poses


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labels", type=Path, default=DATA / "labels.csv")
    ap.add_argument("--samples", type=Path, default=DATA / "samples")
    ap.add_argument("--out", type=Path, default=DATA / "models" / "actions.joblib")
    ap.add_argument("--redo-poses", action="store_true")
    args = ap.parse_args()

    features, labels, groups = [], [], []
    for name, events in read_labels(args.labels).items():
        clip = args.samples / name
        if not clip.exists():
            print(f"skip {name}: not in {args.samples}")
            continue
        poses = load_poses(clip, args.redo_poses)
        found = float(np.mean(~np.isnan(poses[:, 0, 0]))) if len(poses) else 0.0
        x, y = clip_samples(poses, events)
        print(f"{name}: {len(poses)} frames, person found in {found:.0%}, samples {dict(Counter(y))}")
        features += x
        labels += y
        groups += [name] * len(y)

    counts = Counter(labels)
    print(f"\nall samples: {dict(counts)}")
    if len(counts) < 2:
        print("Need at least two labels (for example pocket and normal) to train.")
        return 1
    x, y = np.array(features), np.array(labels)
    model = RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=0)
    if len(set(groups)) >= 2:
        # Test each clip with a model that never saw it: the honest score for new footage.
        guess = cross_val_predict(model, x, y, groups=groups, cv=LeaveOneGroupOut())
        print("\nscore on unseen clips:\n" + classification_report(y, guess, zero_division=0))
    model.fit(x, y)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, args.out)
    print(f"saved {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
