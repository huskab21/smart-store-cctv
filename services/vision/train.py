"""Train the action classifier from labelled clips.

  .venv/bin/python train.py                     # every dataset under ../../data (see below)
  .venv/bin/python train.py --publish           # ...and a model for the browser demo, from data/public/ only
  .venv/bin/python train.py --data ../../data/public/mnnit-shoplifting   # only these folders
  .venv/bin/python train.py --redo-poses        # re-extract poses after changing the pose model
  .venv/bin/python train.py --out old.joblib    # the first trainer: RandomForest on 1 s windows

A dataset is a folder with labels.csv (file,start_s,end_s,label,note) and its clips next to it, in samples/ or in
clips/. With no --data that is ../../data itself plus every folder in ../../data/public/ (fetch_public.py).
Poses are cached in data/out/poses/. The model goes to data/models/actions.json: boosted trees (XGBoost) written
as plain JSON, read by action_model.py here and by action-model.js in the browser.

Two programs use the model and they read poses differently, so every clip is read both ways (--poses):
  frame   MediaPipe in video mode on the whole frame: the browser demo
  boxes   RF-DETR finds the person, MediaPipe reads the pose in that box one image at a time: detect.py
  rtm     as boxes, with RTMPose-m in place of MediaPipe: detect.py --pose rtm, its default (--poses rtm; poses.RtmPoseFinder)
A model taught on one kind caught 39 of 92 unseen thefts read the other way; taught on both, 53 (frame) and 50 (boxes).

The demo's model sits in git and on the public site, so --publish trains it only on the datasets under
data/public/ (open licences, see docs/licenses.md). Clips from shops or from the internet stay in the first model.
"""

import argparse
import csv
import json
import shutil
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

import action_features as af
import actions
from action_model import FORMAT, VERSION, ActionModel
from poses import download_pose_model

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DEMO_MODEL = ROOT / "landing" / "demo" / "action-model.json"
SOURCES = ("frame", "boxes", "rtm")  # the ways a clip's poses are read, see the top of this file
DEFAULT_SOURCES = ("frame", "boxes")  # rtm on request: --publish keeps the browser demo's model as it was
USED_BY = {"frame": "browser demo", "boxes": "detect.py", "rtm": "detect.py --pose rtm"}
DETECTOR = Path(__file__).parent / "models" / "rfdetr-nano.xml"  # detect.py's person detector, for "boxes"
DETECT_EVERY = 2  # "boxes": the detector runs on every other pose, as in detect.py (5 and 10 times a second)
DETECT_CONF = 0.4  # detect.py's --conf
Event = tuple[float, float, str]

HIDING = tuple(label for label in actions.ACTIONS if label != "normal")
MAX_JUMP = 0.25  # hip centre moving this share of the frame between two poses = the pose model changed person
FOLDS = 5
ALERT_HITS = 3  # windows in a row above the bar before an alert (STEP apart, so 0.4 s)
ALERT_COOLDOWN_S = 5.0
MAX_FALSE_CLIPS = 0.05  # the bar is set so at most this share of unseen normal clips alerts
# Picked on unseen clips of the MNNIT set (8 ways to split it): deeper trees gave the best average precision.
TREES = dict(n_estimators=300, max_depth=6, learning_rate=0.05, subsample=0.8, colsample_bytree=0.6,
             min_child_weight=5, reg_lambda=2.0, tree_method="hist", n_jobs=4, random_state=0)


@dataclass
class Dataset:
    name: str
    labels: Path
    folders: list[Path]
    public: bool = False  # under data/public/: an open licence, so a model made from it may be published


@dataclass
class Clip:
    key: str  # "<dataset>/<file>": the group for testing on unseen clips
    path: Path
    events: list[Event]
    poses: np.ndarray  # (frames, 33, 3) at af.FPS
    aspect: float
    source: str = "frame"  # one of SOURCES: how the poses were read


def read_labels(path: Path) -> dict[str, list[Event]]:
    events: dict[str, list[Event]] = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            events.setdefault(row["file"], []).append((float(row["start_s"]), float(row["end_s"]), row["label"].strip()))
    return events


def merge_events(events: list[Event]) -> list[Event]:
    """Rows of one label that overlap (a clip labelled twice) become one event."""
    merged: list[Event] = []
    for begin, end, label in sorted(events):
        same = next((i for i, (b, e, lab) in enumerate(merged) if lab == label and begin <= e and end >= b), None)
        if same is None:
            merged.append((begin, end, label))
        else:
            merged[same] = (min(merged[same][0], begin), max(merged[same][1], end), label)
    return merged


def find_datasets(folders: list[Path] | None) -> list[Dataset]:
    if not folders:
        public = sorted(p for p in (DATA / "public").glob("*") if p.is_dir()) if (DATA / "public").is_dir() else []
        folders = [DATA, *public]
    found = []
    for folder in folders:
        labels = folder / "labels.csv"
        if labels.exists():
            found.append(Dataset(folder.resolve().name, labels, [folder, folder / "samples", folder / "clips"],
                                 folder.resolve().parent == (DATA / "public").resolve()))
    return found


def pose_frames(clip: Path, fisheye: bool = False):
    """The clip's frames at af.FPS a second as (seconds, frame): the frame at or just after each tick."""
    video = cv2.VideoCapture(str(clip))
    unwrap = None
    if fisheye:  # ceiling 360° camera: learn on the same unwrapped strips detect.py --fisheye sees
        from fisheye import FisheyeUnwrap

        unwrap = FisheyeUnwrap(None)
    clip_fps = video.get(cv2.CAP_PROP_FPS) or 25
    index = taken = 0
    while True:
        ok, frame = video.read()
        if not ok:
            break
        seconds = index / clip_fps
        index += 1
        if seconds * af.FPS < taken - 1e-6:
            continue
        taken += 1
        yield seconds, unwrap.unwrap(frame) if unwrap else frame
    video.release()


_boxes: dict = {}  # "boxes", "rtm": one detector and one pose reader per source per process (the pool keeps its workers)


def extract_poses(clip: Path, fisheye: bool = False, source: str = "frame") -> tuple[np.ndarray, float]:
    """((frames, 33, 3) of x, y, visibility at af.FPS frames per second, frame width / height); NaN = no person.

    source is one of SOURCES: "frame" reads the whole frame the way the browser demo does, "boxes" reads inside the
    detector's box the way detect.py does.
    shortcut: one person per frame (the most prominent, or the largest box), upgrade to tracked people when clips
    have crowds.
    """
    poses, aspect = [], 1.0
    if source in ("boxes", "rtm"):
        if not _boxes:
            from detector import detect_people, load_detector

            _boxes.update(model=load_detector(DETECTOR, "CPU", 2), people=detect_people)
        if source not in _boxes:
            from poses import PoseFinder, RtmPoseFinder

            _boxes[source] = RtmPoseFinder() if source == "rtm" else PoseFinder()
        box = None
        for _, frame in pose_frames(clip, fisheye):
            aspect = frame.shape[1] / frame.shape[0]
            if len(poses) % DETECT_EVERY == 0:
                people = _boxes["people"](_boxes["model"], frame, DETECT_CONF)
                box = people.xyxy[int(people.box_area.argmax())] if len(people) else None
            poses.append((_boxes[source].find(frame, box) if box is not None else None) or af.NO_POSE)
        return np.array(poses, dtype=np.float32).reshape(-1, 33, 3), aspect
    options = vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(download_pose_model())),
                                           running_mode=vision.RunningMode.VIDEO, num_poses=1)
    with vision.PoseLandmarker.create_from_options(options) as landmarker:
        for seconds, frame in pose_frames(clip, fisheye):
            aspect = frame.shape[1] / frame.shape[0]
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            found = landmarker.detect_for_video(image, int(seconds * 1000)).pose_landmarks
            poses.append([[p.x, p.y, p.visibility or 0.0] for p in found[0]] if found else af.NO_POSE)
    return np.array(poses, dtype=np.float32).reshape(-1, 33, 3), aspect


def load_poses(clip: Path, dataset: str, redo: bool, fisheye: bool = False, source: str = "frame") -> tuple[np.ndarray, float]:
    kind = (".fisheye" if fisheye else "") + ("" if source == "frame" else f".{source}")
    cache = DATA / "out" / "poses" / dataset / f"{clip.stem}{kind}.npz"
    if cache.exists() and not redo:
        with np.load(cache) as saved:
            return saved["poses"], float(saved["aspect"])
    poses, aspect = extract_poses(clip, fisheye, source)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, poses=poses, aspect=aspect)
    return poses, aspect


def _load(job: tuple[Path, str, bool, bool, str]) -> tuple[np.ndarray, float]:
    return load_poses(*job)


def load_clips(datasets: list[Dataset], redo: bool, fisheye: bool, jobs: int,
               sources: tuple[str, ...] = ("frame",)) -> list[Clip]:
    """Every labelled clip, once per pose source."""
    todo = []
    for dataset in datasets:
        for name, events in read_labels(dataset.labels).items():
            path = next((folder / name for folder in dataset.folders if (folder / name).exists()), None)
            if path is None:
                print(f"skip {name}: not in {dataset.folders[0]}")
            else:
                todo += [(dataset.name, name, path, merge_events(events), source) for source in sources]
    work = [(path, dataset, redo, fisheye, source) for dataset, _, path, _, source in todo]
    if jobs > 1 and len(work) > 1:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            loaded = list(pool.map(_load, work, chunksize=2))
    else:
        loaded = [_load(job) for job in work]
    return [Clip(f"{dataset}/{name}", path, events, poses, aspect, source)
            for (dataset, name, path, events, source), (poses, aspect) in zip(todo, loaded)]


def steady(poses: np.ndarray, aspect: float) -> bool:
    """False when the hip centre jumps: with one pose per frame, that is the pose model switching to another person."""
    hips = poses[:, [af.L_HIP, af.R_HIP], :2].mean(axis=1) * (aspect, 1.0)
    hips = hips[~np.isnan(hips[:, 0])]
    return len(hips) < 2 or float(np.hypot(*np.diff(hips, axis=0).T).max()) <= MAX_JUMP


def clip_windows(clip: Clip) -> list[tuple[float, str | None, np.ndarray | None]]:
    """Slide a window over one clip. One (end time s, label or None, features or None) per window, in order:
    a None label is too close to an event's edge to count, None features mean the person could not be read."""
    rows = []
    for first in range(0, len(clip.poses) - af.WINDOW + 1, af.STEP):
        centre = (first + af.WINDOW / 2) / af.FPS
        label = actions.window_label(centre - actions.WINDOW_S / 2, clip.events)
        window = clip.poses[first:first + af.WINDOW].astype(np.float64)
        features = af.window_features(window, clip.aspect) if steady(window, clip.aspect) else None
        rows.append(((first + af.WINDOW) / af.FPS, label, features))
    return rows


def alert_times(rows: list[tuple[float, float | None]], min_prob: float, hits: int = ALERT_HITS,
                cooldown_s: float = ALERT_COOLDOWN_S) -> list[float]:
    """When ActionWatch would alert on one clip, given (window end s, chance or None) in order."""
    alerts, streak, last = [], 0, -1e9
    for end, prob in rows:
        streak = streak + 1 if prob is not None and prob >= min_prob else 0
        if streak >= hits and end - last >= cooldown_s:
            alerts.append(end)
            last, streak = end, 0
    return alerts


def alert_score(clips: list[Clip], chances: list[list[tuple[float, float | None]]], min_prob: float) -> dict:
    """Alerts on unseen clips, judged by the label rows. An alert inside a hiding row, or up to 1 s after it,
    catches that clip's theft; inside a `normal` row it is a false alert. Time with no row and other labels
    (unsure, walkout) are not judged. A normal clip has normal rows and no hiding row."""
    thefts = caught = quiet_clips = noisy_clips = 0
    false_alerts, quiet_s = 0, 0.0
    for clip, rows in zip(clips, chances):
        alerts = alert_times(rows, min_prob)
        hiding = [(begin, end) for begin, end, label in clip.events if label in HIDING]
        normal = [(begin, end) for begin, end, label in clip.events if label == "normal"]
        in_theft = [any(begin <= at <= end + 1.0 for begin, end in hiding) for at in alerts]
        false = sum(not hit and any(begin <= at <= end for begin, end in normal) for at, hit in zip(alerts, in_theft))
        false_alerts += false
        quiet_s += sum(max(0.0, min(end, len(clip.poses) / af.FPS) - begin) for begin, end in normal)
        if hiding:
            thefts += 1
            caught += any(in_theft)
        elif normal:
            quiet_clips += 1
            noisy_clips += bool(false)
    return {"minProb": min_prob, "thefts": thefts, "caught": caught, "normalClips": quiet_clips,
            "normalClipsAlerting": noisy_clips, "falseAlertsPerHour": round(false_alerts / max(quiet_s / 3600, 1e-9), 1)}


def choose_bar(clips: list[Clip], chances: list[list[tuple[float, float | None]]]) -> dict:
    """The lowest bar that lets at most MAX_FALSE_CLIPS of the unseen normal clips alert."""
    for cents in range(30, 100):  # whole hundredths, so the bar that was scored is exactly the bar that is saved
        score = alert_score(clips, chances, cents / 100)
        if score["normalClipsAlerting"] <= MAX_FALSE_CLIPS * max(score["normalClips"], 1):
            return score
    return alert_score(clips, chances, 0.99)


def of_source(clips: list[Clip], chances: list, source: str) -> tuple[list[Clip], list]:
    rows = [i for i, clip in enumerate(clips) if clip.source == source]
    return [clips[i] for i in rows], [chances[i] for i in rows]


def source_bars(clips: list[Clip], chances: list[list[tuple[float, float | None]]]) -> dict[str, float]:
    """The alert bar per way of reading poses: the browser and detect.py each get the bar that keeps their own
    kind of unseen normal clips quiet."""
    return {source: choose_bar(*of_source(clips, chances, source))["minProb"]
            for source in SOURCES if any(clip.source == source for clip in clips)}


def export_model(booster, classes: list[str], sample: np.ndarray, alert: dict, trained: dict, scores: dict) -> dict:
    """An XGBoost booster as the plain JSON that action_model.py and action-model.js read."""
    learner = json.loads(bytes(booster.save_raw("json")))["learner"]["gradient_booster"]["model"]
    trees = []
    for tree, group in zip(learner["trees"], learner["tree_info"]):
        left, right = tree["left_children"], tree["right_children"]
        leaf = [child == -1 for child in left]
        trees.append({"g": int(group),
                      "f": [-1 if is_leaf else int(f) for f, is_leaf in zip(tree["split_indices"], leaf)],
                      "t": [float(v) for v in tree["split_conditions"]],  # a leaf keeps its value here
                      "l": [0 if is_leaf else int(c) for c, is_leaf in zip(left, leaf)],
                      "r": [0 if is_leaf else int(c) for c, is_leaf in zip(right, leaf)]})
    binary = len(classes) == 2
    spec = {"format": FORMAT, "version": VERSION, "classes": classes,
            "objective": "binary:logistic" if binary else "multi:softprob", "base": [0.0] * (1 if binary else len(classes)),
            "features": {"version": af.VERSION, "count": af.COUNT, "fps": af.FPS, "window": af.WINDOW, "step": af.STEP},
            "alert": alert, "trained": trained, "scores": scores, "trees": trees}
    # XGBoost keeps its starting score in a form that changed between versions: measure it instead of parsing it.
    import xgboost

    sample = np.asarray(sample, dtype=np.float32)
    true = booster.predict(xgboost.DMatrix(sample), output_margin=True).reshape(len(sample), -1)
    gap = true - ActionModel(spec).margins(sample)
    spec["base"] = [float(v) for v in np.median(gap, axis=0)]
    if float(np.abs(gap - np.median(gap, axis=0)).max()) > 1e-3:
        raise RuntimeError("exported trees do not reproduce the XGBoost model")
    probe = sample[0].astype(np.float64)
    spec["selftest"] = {"x": [float(v) for v in probe], "p": [float(v) for v in ActionModel(spec).predict_proba(probe[None])[0]]}
    return spec


def write_model(spec: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(spec, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


def train_trees(clips: list[Clip], out: Path) -> int:
    """Boosted trees on action_features.py windows, scored on clips the model never saw, saved as plain JSON."""
    from sklearn.metrics import average_precision_score, roc_auc_score
    from sklearn.model_selection import StratifiedGroupKFold
    from xgboost import XGBClassifier

    windows = [clip_windows(clip) for clip in clips]
    used = [(i, label, f) for i, rows in enumerate(windows) for _, label, f in rows if label and f is not None]
    x = np.array([f for _, _, f in used], dtype=np.float32)
    y = np.array([label for _, label, _ in used])
    names = sorted({clip.key for clip in clips})
    clip_of = np.array([names.index(clip.key) for clip in clips])  # a clip read two ways (SOURCES) is still one clip
    stream = np.array([i for i, _, _ in used], dtype=int)
    groups = clip_of[stream] if len(used) else stream
    sources = [source for source in SOURCES if any(clip.source == source for clip in clips)]
    counts = Counter(y.tolist())
    print(f"\n{len(names)} clips read as {' + '.join(sources)}, {len(y)} windows: {dict(counts)}")
    if not counts.get("normal") or len(counts) < 2:
        print("Need normal windows and at least one hiding label (pocket, chest or bag) to train.")
        return 1
    # Every hiding place is one class, "suspicious": the place of an alert comes from the body zones in rules.py.
    # A model that names the place was tried on 2026-12-14 (61 bag and 31 pocket clips of the lab set): it caught
    # fewer thefts at the same false alerts (52 against 59 of 92) and called most pocket and chest hides in shop
    # footage "bag". The labels keep the place, so this can be tried again when shop recordings exist.
    classes = ["normal", "suspicious"]
    target = (y != "normal").astype(int)

    def fit(rows: np.ndarray) -> XGBClassifier:
        return XGBClassifier(**TREES).fit(x[rows], target[rows])

    def chance(model: XGBClassifier, features: np.ndarray) -> np.ndarray:
        return 1 - model.predict_proba(features)[:, 0]  # everything but "normal"

    scores: dict = {}
    theft = np.array([any(label in HIDING for _, _, label in clip.events) for clip in clips])
    thefts = len({key for key, hides in zip(clip_of.tolist(), theft.tolist()) if hides})
    folds = min(FOLDS, thefts, len(names) - thefts)
    if folds >= 2:
        # Each clip is judged by a model that never saw it: the honest score for new footage of the same kind.
        chances: list[list[tuple[float, float | None]]] = [[(end, None) for end, _, _ in rows] for rows in windows]
        held_out = np.full(len(y), np.nan)
        splitter = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=0)
        for train_rows, test_rows in splitter.split(x, theft[stream], groups):
            model = fit(train_rows)
            held_out[test_rows] = chance(model, x[test_rows])
            tested = set(groups[test_rows].tolist())
            for i in (i for i in range(len(clips)) if clip_of[i] in tested):
                usable = [k for k, (_, _, f) in enumerate(windows[i]) if f is not None]
                if usable:
                    probs = chance(model, np.array([windows[i][k][2] for k in usable], dtype=np.float32))
                    for k, p in zip(usable, probs):
                        chances[i][k] = (windows[i][k][0], float(p))
        is_hiding = y != "normal"
        bars = source_bars(clips, chances)
        brief = ("thefts", "caught", "normalClips", "normalClipsAlerting", "falseAlertsPerHour")
        scores = {"folds": folds, "windowAuc": round(float(roc_auc_score(is_hiding, held_out)), 3),
                  "windowAveragePrecision": round(float(average_precision_score(is_hiding, held_out)), 3),
                  "poses": {}}
        print(f"\nscore on unseen clips ({folds} folds): window AUC {scores['windowAuc']}, "
              f"average precision {scores['windowAveragePrecision']}")
        print(f"alerts ({ALERT_HITS} windows in a row above the bar of the program that reads the poses):")
        for source in sources:
            s = alert_score(*of_source(clips, chances, source), bars[source])
            scores["poses"][source] = {"minProb": bars[source], **{key: s[key] for key in brief}}
            print(f"  {source} ({USED_BY[source]}), bar {bars[source]}: caught {s['caught']} of {s['thefts']} thefts, "
                  f"{s['normalClipsAlerting']} of {s['normalClips']} normal clips alert, "
                  f"{s['falseAlertsPerHour']} false alerts per hour of normal footage")
        for bar in (0.5, 0.6, 0.7, 0.8, 0.9):
            line = []
            for source in sources:
                s = alert_score(*of_source(clips, chances, source), bar)
                line.append(f"{source} caught {s['caught']}/{s['thefts']}, normal clips alerting "
                            f"{s['normalClipsAlerting']}/{s['normalClips']}, {s['falseAlertsPerHour']} false/h")
            print(f"  bar {bar}: " + "; ".join(line))
        datasets = sorted({clip.key.split("/")[0] for clip in clips})
        if len(datasets) > 1:  # the same bars, one line per dataset: a lab set and shop footage rarely score alike
            scores["datasets"] = {}
            for name in datasets:
                mine = [i for i, clip in enumerate(clips) if clip.key.split("/")[0] == name]
                line = []
                for source in sources:
                    s = alert_score(*of_source([clips[i] for i in mine], [chances[i] for i in mine], source), bars[source])
                    scores["datasets"].setdefault(name, {})[source] = {key: s[key] for key in brief}
                    line.append(f"{source} caught {s['caught']}/{s['thefts']}, normal clips alerting "
                                f"{s['normalClipsAlerting']}/{s['normalClips']}, {s['falseAlertsPerHour']} false/h")
                print(f"  {name}: " + "; ".join(line))
    else:
        print("\nToo few clips to test on unseen ones: the alert bar stays at 0.8, unmeasured.")
        bars = {}

    model = fit(np.arange(len(y)))
    spec = export_model(model.get_booster(), classes, x[: min(len(x), 2000)],
                        {"minProb": max(bars.values(), default=0.8), **({"minProbFor": bars} if bars else {}),
                         "hits": ALERT_HITS, "cooldownS": ALERT_COOLDOWN_S},
                        {"date": date.today().isoformat(), "clips": len(names), "windows": int(len(y)),
                         "labels": {k: int(v) for k, v in sorted(counts.items())},
                         "datasets": sorted({clip.key.split("/")[0] for clip in clips}), "poses": sources}, scores)
    write_model(spec, out)
    print(f"saved {out} ({out.stat().st_size // 1024} KB, {len(spec['trees'])} trees)")
    return 0


def train_forest(clips: list[Clip], out: Path) -> int:
    """The first trainer: a RandomForest on 1 s windows (actions.py), saved with joblib."""
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import classification_report
    from sklearn.model_selection import LeaveOneGroupOut, cross_val_predict

    features, labels, groups = [], [], []
    for clip in clips:
        x, y = actions.clip_samples(clip.poses[:, :, :2], clip.events)
        print(f"{clip.key}: {len(clip.poses)} frames, samples {dict(Counter(y))}")
        features += x
        labels += y
        groups += [clip.key] * len(y)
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
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out)
    print(f"saved {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, action="append", help="dataset folder (labels.csv + clips); repeat for more")
    ap.add_argument("--labels", type=Path, help="one labels.csv, with --samples: the old way to name a dataset")
    ap.add_argument("--samples", type=Path, help="folder with the clips of --labels")
    ap.add_argument("--out", type=Path, default=DATA / "models" / "actions.json",
                    help="actions.json (boosted trees), or a .joblib name for the first RandomForest trainer")
    ap.add_argument("--publish", action="store_true",
                    help=f"also write {DEMO_MODEL.relative_to(ROOT)} for the browser demo, trained on data/public/ only")
    ap.add_argument("--poses", nargs="+", choices=SOURCES, default=list(DEFAULT_SOURCES),
                    help="how the clips' poses are read: frame (as the browser demo does), boxes (as detect.py does), "
                         "rtm (as detect.py --pose rtm does); default frame and boxes")
    ap.add_argument("--redo-poses", action="store_true")
    ap.add_argument("--fisheye", action="store_true", help="clips from a ceiling 360° camera: unwrap like detect.py --fisheye")
    ap.add_argument("--jobs", type=int, default=4, help="clips read at once when poses are not cached yet")
    args = ap.parse_args()

    if args.labels:
        samples = args.samples or args.labels.parent / "samples"
        datasets = [Dataset(args.labels.resolve().parent.name, args.labels, [samples])]
    else:
        datasets = find_datasets(args.data)
    if not datasets:
        print("No labels.csv found. Label clips first (data/labels.csv) or run fetch_public.py.")
        return 1
    sources = tuple(source for source in SOURCES if source in args.poses)
    if args.out.suffix == ".joblib":
        sources = ("frame",)  # the first trainer knows whole-frame poses only
    elif {"boxes", "rtm"} & set(sources) and not DETECTOR.exists():
        sources = tuple(source for source in sources if source == "frame")
        print(f"models/{DETECTOR.name} is missing (export_model.py makes it): "
              + ("clips are read as whole frames only, so the model will fit the browser demo better than detect.py."
                 if sources else "poses cannot be read the way detect.py reads them."))
    if not sources:
        return 1
    clips = load_clips(datasets, args.redo_poses, args.fisheye, args.jobs, sources)
    for dataset in datasets:
        for source in sources:
            mine = [clip for clip in clips if clip.key.startswith(dataset.name + "/") and clip.source == source]
            found = float(np.mean([np.mean(~np.isnan(c.poses[:, 0, 0])) for c in mine if len(c.poses)])) if mine else 0.0
            print(f"{dataset.name} ({source}): {len(mine)} clips, {sum(len(c.poses) for c in mine)} poses, person found in {found:.0%}")
    if not clips:
        return 1
    if args.out.suffix == ".joblib":
        return train_forest(clips, args.out)
    status = train_trees(clips, args.out)
    if status or not args.publish:
        return status
    open_names = {dataset.name for dataset in datasets if dataset.public}
    open_clips = [clip for clip in clips if clip.key.split("/")[0] in open_names]
    if not open_clips:
        print("\n--publish: no dataset under data/public/, so the demo's model was left as it is.")
        return 1
    if len(open_clips) == len(clips):
        shutil.copyfile(args.out, DEMO_MODEL)
        print(f"saved {DEMO_MODEL} for the browser demo (the same model)")
        return 0
    print(f"\n--publish: the demo's model is public, so it learns only from data/public/ ({', '.join(sorted(open_names))}).")
    return train_trees(open_clips, DEMO_MODEL)


if __name__ == "__main__":
    sys.exit(main())
