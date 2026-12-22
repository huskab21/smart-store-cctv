"""Smallest vision prototype: person detection + ByteTrack + the painted shelf zone.

Sized for one small shop (30-100 m2, 5-10 people). Reads an RTSP stream or a video
file and prints one JSON line each time a tracked person enters or leaves the shelf zone.
"""

import argparse
import json
import os
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import psutil
import supervision as sv
from trackers import ByteTrackTracker

import clips
from box_log import BoxWriter
from action_watch import ActionWatch
from alerts import notify
from detector import MotionGate, detect_people, load_detector
from faces import FaceWatch
from labels import FLAG_S, draw_people, draw_points, find_font, person_label
from live_picture import LiveWriter

ALERT_GAP_S = 60.0  # seconds between two alerts about the same person
VERIFY_WAIT_S = 15.0  # --verify-shelf: a person still in front of the spot this long after a theft gets the alert anyway
from poses import PoseFinder, RtmPoseFinder
from rules import Rules, hand_point, step_person
from score import ALERT_THRESHOLD, ScoreState, signal_from_event, step_score, theft_text
from shelf_change import ShelfChange
from shelf_proof import ShelfProof
from screen_source import LiveCapture, open_source

DEFAULT_MODEL = Path(__file__).parent / "models" / "rfdetr-nano.xml"
# The action model, first one found that has an alert bar for --pose: copied next to the detector (shop PC), fresh
# from train.py, the RTMPose model in git (train.py --poses rtm), the browser demo's.
ROOT = Path(__file__).resolve().parents[2]
ACTION_MODELS = (Path(__file__).parent / "models" / "actions.json", ROOT / "data" / "models" / "actions.json",
                 Path(__file__).parent / "action-model-rtm.json", ROOT / "landing" / "demo" / "action-model.json")
POSE_SOURCE = {"rtm": "rtm", "mediapipe": "boxes"}  # --pose -> train.py's name for that way of reading poses
# DVRs over UDP drop packets and the frames smear; TCP is slower to start but clean.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")


PLACE_TEXT = {"pocket": "халаасандаа", "chest": "хувцасныхаа дотор", "bag": "цүнхэндээ", "walkout": "төлбөргүй гарсан"}
HIDDEN_TEXT = "нуусан"  # the model saw a hiding movement but no hand was in a pocket / chest / bag zone
FORGET_S = 10  # a track unseen this long loses its hand state
ACTION_AFTER_SHELF_S = 5  # with --actions, keep reading poses this long after a person was at the shelf


def default_actions(source: str) -> Path | None:
    """First of ACTION_MODELS with an alert bar for this pose reader: a model taught on other poses is unreliable."""
    for path in ACTION_MODELS:
        try:
            if source in json.loads(path.read_text(encoding="utf-8")).get("alert", {}).get("minProbFor", {}):
                return path
        except (OSError, ValueError):
            continue
    return None


def overlaps(box: np.ndarray, area: tuple[float, float, float, float]) -> bool:
    return box[0] < area[2] and box[2] > area[0] and box[1] < area[3] and box[3] > area[1]


CAMERA = ""  # --camera: put in every event line, so one log can hold several cameras
SAVER: clips.ClipSaver | None = None  # set by main() for a live stream when supabase.txt exists


def emit(event: dict, clip_start: datetime | None = None) -> str:
    """One JSON line per event; "at" is the DVR's time (clip start + t for a cloud clip, else wall time). Returns "at"."""
    at = (clip_start + timedelta(seconds=event["t"])).strftime("%Y-%m-%d %H:%M:%S") if clip_start else time.strftime("%Y-%m-%d %H:%M:%S")
    print(json.dumps({"at": at, **({"cam": CAMERA} if CAMERA else {}), **event}), flush=True)
    if SAVER:
        SAVER.mark(event["t"], event["event"])
    return at


def model_text(place: str | None, prob: float, track: int) -> str:
    """The Telegram / popup line for an alert of the action model."""
    did = f"{PLACE_TEXT[place]} хийсэн" if place in PLACE_TEXT else HIDDEN_TEXT
    return f"AI загвар: бараагаа {did} байж магадгүй ({prob:.0%}, #{track})"


def between_frames(step: int, fps: float, pose_rate: float) -> set[int]:
    """Which of the source frames skipped between two analysed ones (1..step-1) get a pose for the action model,
    so it sees about pose_rate poses a second whatever the camera's frame rate."""
    if pose_rate <= 0:
        return set()
    poses = max(1, round(step * pose_rate / fps))  # poses per analysed frame, that frame's own included
    return {round(step * k / poses) for k in range(1, poses)} - {0, step}


def lower_priority() -> None:
    """Run below the cash-register software so the till never waits on us."""
    me = psutil.Process()
    me.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 10)


def parse_zone(text: str, width: int, height: int) -> list[np.ndarray]:
    """Zone file -> the pixel corners of each painted part. Either one outline as the demo stores it,
    [{"x":0..1,"y":0..1}, ...] with 3+ corners, or a list of such outlines (pick_zone.py: one per painted part)."""
    parts = json.loads(text)
    if isinstance(parts, list) and parts and isinstance(parts[0], dict):
        parts = [parts]
    if not isinstance(parts, list) or not parts:
        raise ValueError("zone needs 3 or more corners")
    rings = []
    for points in parts:
        if not isinstance(points, list) or len(points) < 3:
            raise ValueError("zone needs 3 or more corners")
        corners = []
        for p in points:
            x, y = float(p["x"]), float(p["y"])
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise ValueError("zone corners must be normalised 0..1")
            corners.append([round(x * width), round(y * height)])
        rings.append(np.array(corners, dtype=np.int32))
    return rings


def one_ring(rings: list[np.ndarray], width: int, height: int) -> list[tuple[float, float]]:
    """Every painted part as one normalised outline for rules.in_polygon (even-odd): each part is walked from
    the corner (0, 0) and back, so the joining edges are crossed twice and cancel."""
    out: list[tuple[float, float]] = []
    for ring in rings:
        points = [(x / width, y / height) for x, y in ring.tolist()]
        out += points if len(rings) == 1 else [(0.0, 0.0), *points, points[0]]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="rtsp://... URL, a video file path, 0 for this PC's webcam, or screen / screen:left / screen:X,Y,W,H")
    ap.add_argument("--zone", required=True, help='shelf outline as JSON or a .json file from pick_zone.py, e.g. \'[{"x":0.2,"y":0.3},...]\'')
    ap.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="OpenVINO IR from export_model.py")
    ap.add_argument("--device", default="CPU", help="OpenVINO device: CPU, GPU (Intel iGPU) or AUTO; "
                    "DML or DML:1 = a DirectX 12 graphics card (detector.py)")
    ap.add_argument("--threads", type=int, default=2, help="CPU threads for the model")
    ap.add_argument("--conf", type=float, default=0.4, help="min person confidence")
    # Defaults sized for a shop's cash-register PC (weak CPU, no GPU).
    ap.add_argument("--rate", type=float, default=5, help="frames analysed per second; the rest are skipped")
    ap.add_argument("--show", action="store_true", help="open a window with the people's boxes and labels")
    ap.add_argument("--threshold", type=int, default=ALERT_THRESHOLD, help="points in 30 s that count as theft (score.py)")
    ap.add_argument("--watchlist", type=Path, help="folder of face photos (<name>.jpg) to recognise")
    ap.add_argument("--clip-start", type=datetime.fromisoformat, help="DVR time of the clip's first frame, e.g. 2026-12-09T14:03:05 (cloud clips)")
    ap.add_argument("--face-match", type=float, default=0.363, help="min face similarity 0..1 (SFace authors' value) for a watchlist hit")
    ap.add_argument("--actions", type=Path,
                    help="action model from train.py: actions.json, or an older actions-<name>.joblib; alerts as model:<place>. "
                         "Default: the first of models/actions.json, data/models/actions.json, action-model-rtm.json and the browser "
                         "demo's model that was taught on --pose poses")
    ap.add_argument("--no-actions", action="store_true", help="rules only: do not load an action model")
    ap.add_argument("--fisheye", action="store_true", help="ceiling 360° camera: unwrap the circle into upright strips first")
    ap.add_argument("--actions-min", type=float, help="min model probability 0..1 for a model alert (default: the bar saved in the model file)")
    ap.add_argument("--own-body-first", action="store_true", help="a hand on the person's own pocket or chest is not taking "
                    "from the shelf, even where the picture puts the painted zone behind it (a camera that looks along the shelf)")
    ap.add_argument("--repick", action="store_true", help="a hand still at the shelf after putting an item back can pick "
                    "the next one in the same reach (a desk people touch before they take something)")
    ap.add_argument("--hide-grace", action="store_true", help="one picture where a hiding hand reads as at the shelf "
                    "does not restart --conceal-dwell-ms (the painted zone lies behind the body)")
    ap.add_argument("--verify-shelf", action="store_true", help="a theft that began with a hand at the shelf is reported only "
                    "if that spot of the shelf looks different once the person has stepped away (shelf_proof.py); a hand "
                    "that only rested there is logged as theft_dropped")
    ap.add_argument("--conceal-dwell-ms", type=float, default=Rules.conceal_dwell_ms, help="how long a hand must stay in "
                    "pocket/chest/bag to count as hiding; raise it where people are flagged before they hide anything")
    ap.add_argument("--camera", default="", help="camera name put in every event line and alert, e.g. 5 (multi_cam.py sets it)")
    ap.add_argument("--no-alerts", action="store_true", help="log only: no popup or Telegram for thefts (multi_cam.py sets it "
                    "while alerts_off.txt exists); the events still go to the log and camera_monitor.py")
    ap.add_argument("--boxes", type=Path, help="folder that keeps what was drawn on each analysed frame (box_log.py), "
                    "so camera_monitor.py can show the tags again when the owner rewinds")
    ap.add_argument("--live", type=Path, help="write the labelled picture to this file, a live_picture.py map "
                    "(the --show view without a window; camera_monitor.py shows them)")
    ap.add_argument("--pose-rate", type=float, default=10, help="poses per second for the action model, read in each watched person's "
                    "last box between analysed frames (the model learnt from 10 a second); 0 = only on analysed frames")
    ap.add_argument("--pose", choices=tuple(POSE_SOURCE), default="rtm",
                    help="pose model read in each person's box: rtm (RTMPose-m, finds far and overhead people) or mediapipe")
    ap.add_argument("--points", action="store_true", help="draw each person's pose points in the --show / --live picture "
                    "(checking the pose model; reads poses of everyone, so slower)")
    args = ap.parse_args()
    if args.actions is None:
        args.actions = default_actions(POSE_SOURCE[args.pose])
    global CAMERA, SAVER
    CAMERA = args.camera
    if not args.model.exists():
        print(f"model not found: {args.model} (run export_model.py on the team PC)", file=sys.stderr)
        return 1
    lower_priority()
    try:
        faces = FaceWatch(args.watchlist, args.face_match) if args.watchlist else None
    except (OSError, ValueError) as err:
        print(f"bad --watchlist: {err}", file=sys.stderr)
        return 1
    try:
        actions = ActionWatch(args.actions, args.actions_min, poses=POSE_SOURCE[args.pose]) if args.actions and not args.no_actions else None
    except (OSError, ValueError, ImportError) as err:
        print(f"bad --actions: {err}", file=sys.stderr)
        return 1
    if actions:  # stderr: stdout carries only the JSON event lines
        print(f"action model: {args.actions} (alert at {actions.min_prob:.2f} x {actions.hits} windows)", file=sys.stderr)

    cap = open_source(args.source, args.fisheye)
    ok, frame = cap.read()
    if not ok:
        print(f"cannot read video from {args.source}", file=sys.stderr)
        return 1
    try:
        zone_text = Path(args.zone).read_text(encoding="utf-8") if args.zone.endswith(".json") else args.zone
        rings = parse_zone(zone_text, frame.shape[1], frame.shape[0])
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f"bad --zone: {err}", file=sys.stderr)
        return 1

    # Frame index / fps is the clip clock (RTSP with no fps falls back to 25); emit() adds wall time for live runs.
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    clock = getattr(cap, "clock", None)  # LiveCapture: seconds since the stream opened
    if isinstance(cap, LiveCapture) and not args.show:  # the --show window runs beside the background watch: no second copy
        SAVER = clips.start(args.camera)
        if SAVER:
            cap.on_frame = SAVER.add
    model = load_detector(args.model, args.device, args.threads)
    motion = MotionGate()
    step = max(1, round(fps / args.rate))  # analyse every step-th source frame
    tracker = ByteTrackTracker(frame_rate=fps / step)
    cyrillic = find_font() is not None
    leave_after = round(fps * 0.5)  # out of the zone this many frames => "leave"; stops flicker on the border
    detections = sv.Detections.empty()
    last_inside: dict = {}  # track id -> last frame index it was inside
    face_tried: dict = {}  # track id -> last frame index its face was checked; -1 once matched
    index = 0
    poses = RtmPoseFinder(args.threads) if args.pose == "rtm" else PoseFinder()
    shown: dict = {}  # --points: track id -> its last pose
    height, width = frame.shape[:2]
    painted = np.zeros((height, width), np.uint8)
    for ring in rings:  # one by one: fillPoly on all at once would leave overlapping parts empty
        cv2.fillPoly(painted, [ring], 1)
    shelf = one_ring(rings, width, height)
    corners = np.concatenate(rings)
    shelf_box = (*corners.min(axis=0), *corners.max(axis=0))
    shelf_change = ShelfChange([[{"x": x / width, "y": y / height} for x, y in ring.tolist()] for ring in rings])
    # At 5 frames/s one missed pose is 200 ms: the grace must cover at least one frame gap.
    rules = Rules(aspect=width / height, drop_grace_ms=max(200, 1500 / args.rate), conceal_dwell_ms=args.conceal_dwell_ms,
                  own_body_first=args.own_body_first, repick=args.repick, hide_grace=args.hide_grace)
    people: dict = {}  # track id -> (hands, last seen s)
    at_shelf_s: dict = {}  # track id -> last time (s) its box touched the shelf, for --actions
    flagged: dict = {}  # track id -> time (s) until its label stays «Сэжигтэй» in the --show window
    watched: dict = {}  # track id -> (box, hand zones) of the people the action model follows on this analysed frame
    between_poses = between_frames(step, fps, args.pose_rate) if actions else set()
    if actions:
        actions.aspect = width / height

    alerted: dict = {}  # track id -> time (s) of its last popup / Telegram message
    scores: dict = {}  # track id -> ScoreState (score.py): only --threshold points in 30 s is theft and alerts
    proof = ShelfProof() if args.verify_shelf else None
    picks: dict = {}  # track id -> [(time s, the spot its hand picked at as it was before, shelf_proof.py)]
    waiting: list = []  # thefts not reported yet: (track, time s, hit, detail, spots), until the person steps away

    def alert(track: int, at_s: float, text: str) -> None:
        """One alert per person a minute: every event still goes to the log, but a stack of popups helps nobody."""
        if args.no_alerts:
            return
        if at_s - alerted.get(track, -ALERT_GAP_S) >= ALERT_GAP_S:
            alerted[track] = at_s
            notify(f"Камер {args.camera}: {text}" if args.camera else text)

    def add_signal(track: int, at_s: float, signal: str, detail: str = "") -> None:
        """Adds a signal's points; a rule or model event under --threshold points only goes to the log, never as theft."""
        state, score, hit = step_score(scores.get(track, ScoreState()), [signal], at_s * 1000, args.threshold)
        scores[track] = state
        if hit:
            spots = [kept for at, kept in picks.get(track, []) if at_s - at <= 30]
            if spots:
                waiting.append((track, at_s, hit, detail, spots))
            else:
                theft(track, at_s, hit, detail, at_s)

    def theft(track: int, at_s: float, hit: dict, detail: str, now_s: float) -> None:
        flagged[track] = now_s + FLAG_S
        at = emit({"t": at_s, "track": track, "event": "theft", "score": hit["score"], "signals": hit["signals"]}, args.clip_start)
        alert(track, at_s, f"{at} {theft_text(hit)} (#{track}){detail}")

    def ask_model(track: int, at_s: float, landmarks, zones: tuple[str, ...]) -> None:
        hit = actions.add(track, at_s, landmarks, zones)
        if hit:
            emit({"t": at_s, "track": track, "event": f"model:{hit[0] or 'hide'}", "p": round(hit[1], 2)}, args.clip_start)
            # detect.py always has a shelf drawn, so a model hit is model_conceal (7): it needs a reach to make 10.
            add_signal(track, at_s, "model_conceal", f" · {model_text(hit[0], hit[1], track)}")

    if args.show:
        # Resizable and small: with a screen: source the window must not cover the captured area.
        cv2.namedWindow("vision", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("vision", 640, max(1, round(640 * height / width)))
        cv2.setWindowProperty("vision", cv2.WND_PROP_TOPMOST, 1)  # opened from a shortcut it must not hide behind other windows

    def draw(picture: np.ndarray, overlay: tuple) -> np.ndarray:
        found, colours, texts, points = overlay
        # The painted zone is not drawn: the owner wants the plain camera picture with only the people marked.
        return draw_points(draw_people(picture.copy(), found.xyxy, colours, texts), points)

    write_live = LiveWriter(args.live).write if args.live else None
    box_log = BoxWriter(args.boxes) if args.boxes else None

    # Live stream: the monitor's picture comes from its own thread, the newest camera frame with the boxes of the
    # last analysed one. Written only after each analysis (0.1-0.6 s a frame, less with 9 cameras) it jumped.
    overlay: list = [None]
    smooth = bool(args.live) and isinstance(cap, LiveCapture)

    def live_loop() -> None:
        seen = 0
        while cap.isOpened():
            with cap.cond:  # every camera frame once, as it arrives: the monitor moves like the stream itself
                cap.cond.wait_for(lambda: cap.seq != seen or not cap.alive, 1)
                seen, picture = cap.seq, cap.frame
            if overlay[0] is not None and picture is not None:
                write_live(draw(picture, overlay[0]))

    if smooth:
        threading.Thread(target=live_loop, daemon=True).start()

    # The loop ends when the stream drops; windows/run.bat restarts the script, which reconnects.
    stats = [time.monotonic(), 0, 0.0]  # since, analysed frames, seconds in the detector
    while ok:
        started = clock() if clock else 0.0  # live: the next analysis is due 1 / --rate after this one *started*
        if clock and time.monotonic() - stats[0] >= 30:  # how far behind the shop the labels can be, in the log
            print(f"stats: {stats[1] / (time.monotonic() - stats[0]):.1f} analysed frames/s, detector "
                  f"{stats[2] / max(stats[1], 1) * 1000:.0f} ms", file=sys.stderr, flush=True)
            stats = [time.monotonic(), 0, 0.0]
        stats[1] += 1
        # Empty, still shop: skip the model. While anyone is tracked keep running it, a still shopper must not vanish.
        if motion.moved(frame) or len(detections):
            began = time.monotonic()
            found_now = detect_people(model, frame, args.conf)
            stats[2] += time.monotonic() - began
            detections = tracker.update(found_now)
            detections = detections[detections.tracker_id >= 0]  # -1 = not yet confirmed
        # Centre, not feet: the camera looks down at the shelf, so feet rarely fall inside the painted part.
        centre = detections.xyxy.reshape(-1, 4)[:, :2] / 2 + detections.xyxy.reshape(-1, 4)[:, 2:] / 2
        in_zone = painted[centre[:, 1].astype(int).clip(0, height - 1), centre[:, 0].astype(int).clip(0, width - 1)] > 0
        # Live stream: the real clock (frames are skipped when the PC is slow); a file: frame index / fps.
        t = round(clock(), 2) if clock else round(index / fps, 2)
        for track in sorted(int(t_id) for t_id, hit in zip(detections.tracker_id, in_zone) if hit):
            if track not in last_inside:
                emit({"t": t, "track": track, "event": "enter"}, args.clip_start)
            last_inside[track] = index
        for track in [k for k, seen in last_inside.items() if index - seen > leave_after]:
            emit({"t": t, "track": track, "event": "leave"}, args.clip_start)
            del last_inside[track]

        for part, share in shelf_change.step(frame, t, detections.xyxy.reshape(-1, 4) / (width, height, width, height)):
            at = emit({"t": t, "event": "shelf_changed", "part": part, "changed": round(share, 2)}, args.clip_start)
            if not args.no_alerts:
                notify((f"Камер {args.camera}: " if args.camera else "") + f"{at} Тавиурын {part}-р хэсэг {share:.0%} өөрчлөгдлөө")

        if proof:
            proof.see(frame, detections.xyxy.reshape(-1, 4) / (width, height, width, height))
            still = []
            for track, at_s, hit, detail, spots in waiting:
                seen = [proof.changed(kept) for kept in spots]
                if True in seen or t - at_s > VERIFY_WAIT_S:  # never stepped away: a false alert is better than a missed theft
                    theft(track, at_s, hit, detail, t)
                elif None in seen:
                    still.append((track, at_s, hit, detail, spots))
                else:
                    emit({"t": t, "track": track, "event": "theft_dropped", "score": hit["score"], "reason": "shelf unchanged"}, args.clip_start)
            waiting = still
            picks = {k: kept for k, v in picks.items() if (kept := [p for p in v if t - p[0] <= 30])}

        # Pose only for people at the shelf or still holding an item: the pose model is the costly part.
        watched = {}
        for track, box in zip(detections.tracker_id, detections.xyxy):
            track = int(track)
            hands = people.get(track, ({}, t))[0]
            if overlaps(box, shelf_box):
                at_shelf_s[track] = t
            recent = actions is not None and t - at_shelf_s.get(track, -1e9) <= ACTION_AFTER_SHELF_S
            if not overlaps(box, shelf_box) and not recent and all(h.phase != "holding" for h in hands.values()):
                if args.points:
                    shown[track] = poses.find(frame, box)
                continue
            landmarks = poses.find(frame, box)
            if args.points:
                shown[track] = landmarks
            hands, events = step_person(hands, landmarks, shelf, t * 1000, rules)
            people[track] = (hands, t)
            for side, event in events:
                emit({"t": t, "track": track, "event": event, "hand": side}, args.clip_start)
                signal = signal_from_event(event)
                if proof and event == "picked" and (point := hand_point(landmarks, side, rules)):
                    picks.setdefault(track, []).append((t, proof.before(point)))
                if signal:
                    place = f" · бараагаа {PLACE_TEXT[event.split(':')[1]]} хийсэн" if event.startswith("suspicious:") else ""
                    add_signal(track, t, signal, place)
            if actions:
                # After the rules, so the model's alert can name the zone a hand is in (pocket / chest / bag).
                watched[track] = (box, tuple(hand.zone for hand in hands.values()))
                ask_model(track, t, landmarks, watched[track][1])
        people = {k: v for k, v in people.items() if t - v[1] <= FORGET_S}
        scores = {k: v for k, v in scores.items() if v.entries and t * 1000 - v.entries[-1][2] <= 30_000}
        if actions:
            actions.forget(t, FORGET_S)
            at_shelf_s = {k: v for k, v in at_shelf_s.items() if t - v <= FORGET_S}
        flagged = {k: v for k, v in flagged.items() if v > t}

        if faces:
            for track, box in zip(detections.tracker_id, detections.xyxy.astype(int)):
                track = int(track)
                last = face_tried.get(track)
                if last == -1 or (last is not None and index - last < fps):  # one try per second per person
                    continue
                face_tried[track] = index
                x1, y1, x2, y2 = np.clip(box, 0, [frame.shape[1], frame.shape[0]] * 2)
                hit = faces.match(frame[y1 : y1 + max((y2 - y1) // 2, 1), x1:x2]) if x2 > x1 and y2 > y1 else None  # top half holds the face
                if hit:
                    face_tried[track] = -1
                    at = emit({"t": t, "track": track, "event": "watchlist", "name": hit[0], "score": round(hit[1], 2)}, args.clip_start)
                    notify(f"{at} Сэжигтэй этгээд: {hit[0]} ({hit[1]:.0%} төстэй)")

        if args.show or args.live:
            ids = [int(i) for i in detections.tracker_id]
            colours = np.array([int(i in flagged) for i in ids], dtype=int)  # 0 normal (green), 1 suspicious (red)
            texts = [person_label(i, i in flagged, actions.prob(i) if actions else None, cyrillic)
                     # always shown, 0 too: with no number the owner took the score for broken
                     + (f" · оноо {sum(e[1] for e in scores[i].entries) if i in scores else 0}" if cyrillic else "") for i in ids]
            overlay[0] = (detections, colours, texts, [shown.pop(i, None) for i in ids] if args.points else [])
            if box_log and ids:
                box_log.add(time.time(), detections.xyxy / (width, height, width, height), colours, texts)
            if args.show or not smooth:
                view = draw(frame, overlay[0])
        if args.live and not smooth:
            write_live(view)
        if args.show:
            cv2.imshow("vision", view)
            # Q or the window's X: without the X check imshow would open the window again on the next frame.
            if cv2.waitKey(1) & 0xFF == ord("q") or cv2.getWindowProperty("vision", cv2.WND_PROP_VISIBLE) < 1:
                break
        if clock:
            # Live: until the next analysis is due (1 / --rate after this one), read poses of the watched people on
            # the newest frames at --pose-rate, evenly spread; nobody watched = just wait. Never behind the shop.
            # From the start of this analysis, not its end: else every cycle waits the detector's time on top.
            next_at = started + 1 / args.rate
            while clock() < next_at:
                if not (watched and actions and args.pose_rate > 0):
                    time.sleep(max(0.0, min(next_at - clock(), 0.2)))
                    continue
                slot = clock() + 1 / args.pose_rate
                got, between = cap.read()
                if not got:
                    break
                at_s = round(clock(), 2)
                for track, (box, zones) in watched.items():
                    ask_model(track, at_s, poses.find(between, box), zones)
                time.sleep(max(0.0, min(slot, next_at) - clock()))
            ok, frame = cap.read()
            index = round(clock() * fps)
            continue
        for skipped in range(1, step):
            if not (watched and skipped in between_poses):
                cap.grab()  # grab() skips a frame without decoding it, so skipping is cheap
                continue
            # The detector rests on these frames, but the action model learnt from 10 poses a second: read the pose
            # again inside each watched person's last box, which is cheap next to the detector.
            got, between = cap.read()
            if got:
                at_s = round(clock(), 2) if clock else round((index + skipped) / fps, 2)
                for track, (box, zones) in watched.items():
                    ask_model(track, at_s, poses.find(between, box), zones)
        ok, frame = cap.read()
        index += step

    for track, at_s, hit, detail, spots in waiting:  # the stream ended before the person stepped away
        theft(track, at_s, hit, detail, at_s)
    cap.release()
    if SAVER:
        SAVER.close()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
