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
from collections import deque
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
from labels import FLAG_S, draw_people, find_font, person_label
from live_picture import LiveWriter

ALERT_GAP_S = 60.0  # seconds between two alerts about the same person
# --verify-shelf: a person still at the shelf this long after a theft gets the alert anyway. 30, not 15: the reader of
# 2026-12-22 15:51 stood there 21 s after the "hid it" and put everything back.
VERIFY_WAIT_S = 30.0
# A theft waits for its shelf visit to end, but in a crowd other people keep the visit open and the tracker hands the
# thief's number to one of them: the man who pocketed a phone at 10:40:40 was reported at 10:41:05, long after he
# had gone (school camera, 2026-12-23). With two or more people at the parts he was at the wait is this short, and
# a part still not judged then counts as "unsure": cut short with only the desk judged "same", the theft of
# 11:01:29 was dropped. Parts he was never at do not count: a man sitting at the far table keeps that one open all day.
CROWD_WAIT_S = 5.0
from poses import PoseFinder
from rules import Rules, hand_point, step_person
from score import ALERT_THRESHOLD, ScoreState, signal_from_event, step_score, theft_text
from shelf_change import ShelfChange
from shelf_proof import DIFF, ShelfProof

# Snatch (owner, 2026-12-22 15:39: ran in, took a book off the desk, gone in 2 s; the tracker and the pose never
# caught up, so the rules saw nothing): somebody at the shelf for at most SNATCH_S, and SNATCH_SETTLE_S after they
# left the painted shelf differs from before by SNATCH_PIXELS..SNATCH_MOST (more = the light, not an item).
# Measured 2026-12-22: the book snatched off the desk 929 and 989 pixels (all lighter); a man who stopped at the
# table by the lockers a second after, unseen by the detector, 218 (all darker); a quiet shelf 0.
# shortcut: an item under about a third of that book is not seen; a second look a few seconds later would allow less.
# Settle 0.4, not 1.0 (owner, 2026-12-22 17:12: the alert came 2-3 s after the hiding): 2 analysed frames at --rate 5.
SNATCH_S, SNATCH_SETTLE_S, SNATCH_PIXELS, SNATCH_MOST = 2.0, 0.4, 300, 0.3
# What a visit did to a painted part, measured on 38 labelled clips, 2026-12-22: an item taken off the desk changed
# 724-1147 pixels all one way (the other way 0), five of five; an item read and put back a little aside changed
# both ways about alike (198/165 ... 758/1306), six of six; nothing touched 0-14.
# shortcut: an item put ONTO a shelf is one way too and reads as taken (clip 2026-12-22_14-15-18).
TAKEN_PIXELS, TAKEN_ONE_WAY = 150, 0.25
HIDE_AFTER_S = 8.0  # a hand at a pocket this long after the visit still belongs to the item taken (16:41: 5 s, 16:37: 6.7 s)
from screen_source import LiveCapture, open_source

DEFAULT_MODEL = Path(__file__).parent / "models" / "rfdetr-nano.xml"
# The action model, first one found: copied next to the detector (shop PC), fresh from train.py, the browser demo's.
ROOT = Path(__file__).resolve().parents[2]
ACTION_MODELS = (Path(__file__).parent / "models" / "actions.json", ROOT / "data" / "models" / "actions.json",
                 ROOT / "landing" / "demo" / "action-model.json")
# DVRs over UDP drop packets and the frames smear; TCP is slower to start but clean.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")


PLACE_TEXT = {"pocket": "халаасандаа", "chest": "хувцасныхаа дотор", "bag": "цүнхэндээ", "walkout": "төлбөргүй гарсан"}
HIDDEN_TEXT = "нуусан"  # the model saw a hiding movement but no hand was in a pocket / chest / bag zone
FORGET_S = 10  # a track unseen this long loses its hand state
GATE_BEFORE_S, GATE_AFTER_S = 3, 3  # 8 s before let a reader through on an old peak (clip 2026-12-22 14:16:28)  # --model-gate: how long before / after a rules "hid it" the model may agree
ACTION_AFTER_SHELF_S = 5 # with --actions, keep reading poses this long after a person was at the shelf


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


LEAD_MAX_S = 0.5  # the live picture's boxes run ahead of the last analysis by at most this
# The live picture is shown this late (owner, 2026-12-22: "the label and points trail the person"): by then the
# analyses before and after each picture are both known, so its boxes and points are found, not guessed.
LIVE_DELAY_S = 0.6
# MediaPipe's 33 points: 11/12 shoulders, 13/14 elbows, 15/16 wrists, 23/24 hips, 25/26 knees, 27/28 ankles.
BONES = ((11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24), (23, 25), (25, 27), (24, 26), (26, 28))


def draw_pose(view: np.ndarray, points: list[tuple[float, float, float]], seen: float = 0.3) -> None:
    """The body's lines (yellow) and joints onto view; wrists red, they are what the rules follow."""
    h, w = view.shape[:2]
    at = [(int(x * w), int(y * h)) if v >= seen else None for x, y, v in points]
    for a, b in BONES:
        if at[a] and at[b]:
            cv2.line(view, at[a], at[b], (0, 220, 255), 1, cv2.LINE_AA)
    for i in sorted({i for bone in BONES for i in bone}):
        if at[i]:
            cv2.circle(view, at[i], 3, (0, 0, 255) if i in (15, 16) else (0, 220, 255), -1, cv2.LINE_AA)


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
    ap.add_argument("--actions", type=Path, default=next((p for p in ACTION_MODELS if p.exists()), None),
                    help="action model from train.py: actions.json, or an older actions-<name>.joblib; alerts as model:<place>. "
                         "Default: models/actions.json, else data/models/actions.json, else the browser demo's model")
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
    ap.add_argument("--quick", action="store_true", help="a thief who takes, hides and walks off within 2-3 s: a pick "
                    "needs 2 analysed pictures, not 300 ms, and one picture of the holding hand at the chest counts as "
                    "hiding once the shelf check finds the item gone (owner, 2026-12-22 17:34, 17:35)")
    ap.add_argument("--points", action="store_true", help="draw the body points (shoulders, elbows, wrists, hips, knees, "
                    "feet) of every person whose pose is being read, on the --show / --live picture")
    ap.add_argument("--model-gate", type=float, default=0, help="a rules 'hid it' (suspicious:*) counts only if the action "
                    "model gave this person at least this probability within GATE_BEFORE_S before / GATE_AFTER_S after it; "
                    "else it is logged as conceal_dropped (reading a book, hands in own pockets). 0 = off")
    ap.add_argument("--camera", default="", help="camera name put in every event line and alert, e.g. 5 (multi_cam.py sets it)")
    ap.add_argument("--no-alerts", action="store_true", help="log only: no popup or Telegram for thefts (multi_cam.py sets it "
                    "while alerts_off.txt exists); the events still go to the log and camera_monitor.py")
    ap.add_argument("--boxes", type=Path, help="folder that keeps what was drawn on each analysed frame (box_log.py), "
                    "so camera_monitor.py can show the tags again when the owner rewinds")
    ap.add_argument("--live", type=Path, help="write the labelled picture to this file, a live_picture.py map "
                    "(the --show view without a window; camera_monitor.py shows them)")
    ap.add_argument("--pose-rate", type=float, default=10, help="poses per second for the action model, read in each watched person's "
                    "last box between analysed frames (the model learnt from 10 a second); 0 = only on analysed frames")
    args = ap.parse_args()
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
        actions = ActionWatch(args.actions, args.actions_min) if args.actions and not args.no_actions else None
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
    poses = PoseFinder()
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
                  own_body_first=args.own_body_first, repick=args.repick, hide_grace=args.hide_grace,
                  # --quick: live runs at 3.5-4.5 pictures/s, where 300 ms is 3 pictures, 0.6 s with the hand at the shelf
                  quick_pick_ms=min(300, 900 / args.rate) if args.quick else 0)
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
    taken: list = []  # visits judged "taken" that still wait for a hand to hide: (first s, last s, part)
    hides: deque = deque(maxlen=50)  # (time s, track) of every hand_in_pocket / suspicious:* event
    visits: deque = deque(maxlen=30)  # judged visits to a painted part: (first s, last s, taken / moved / same / unsure, part)
    parts: list = []  # snatch: each painted part's box, mask, visit [first, last s] and last 3 pictures with nobody at it
    waiting: list = []  # thefts not reported yet: (track, time s, hit, detail, spots), until the person steps away
    crowd_s: dict = {}  # part -> last time (s) two or more people were at it
    been_at: dict = {}  # track id -> {part: last time (s) its box touched it}
    gate = args.model_gate if actions else 0  # --model-gate
    model_high: dict = {}  # track id -> last time (s) the action model gave it >= gate
    held: dict = {}  # track id -> (time s, detail) of a rules "hid it" that waits for the model to agree

    def alert(track: int, at_s: float, text: str) -> None:
        """One alert per person a minute: every event still goes to the log, but a stack of popups helps nobody."""
        if args.no_alerts:
            return
        if at_s - alerted.get(track, -ALERT_GAP_S) >= ALERT_GAP_S:
            alerted[track] = at_s
            # No red popup for a theft (owner, 2026-12-22): camera_monitor.py lists it with the picture of the moment.
            notify(f"Камер {args.camera}: {text}" if args.camera else text, popup=False)

    def add_signal(track: int, at_s: float, signal: str, detail: str = "") -> None:
        """Adds a signal's points; a rule or model event under --threshold points only goes to the log, never as theft."""
        state, score, hit = step_score(scores.get(track, ScoreState()), [signal], at_s * 1000, args.threshold)
        scores[track] = state
        if hit:
            spots = [kept for at, kept in picks.get(track, []) if at_s - at <= 30]  # only for the log now
            if proof:
                waiting.append((track, at_s, hit, detail, spots))
            else:
                theft(track, at_s, hit, detail, at_s)

    def theft(track: int, at_s: float, hit: dict, detail: str, now_s: float, spots: list | None = None) -> None:
        """spots: --verify-shelf's (lighter, darker) pixel counts of each pick spot, in the log to tune that check."""
        flagged[track] = now_s + FLAG_S
        at = emit({"t": at_s, "track": track, "event": "theft", "score": hit["score"], "signals": hit["signals"],
                   **({"spots": spots} if spots else {})}, args.clip_start)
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

    skeletons: list = [{}]  # --points: track id -> its newest pose; a new dict each change, the live thread reads it
    last_box: dict = {}  # track id -> (box, time s) on the analysed frame before, for the boxes' speed

    def find_pose(track: int, picture: np.ndarray, box, at: float) -> list | None:
        landmarks = poses.find(picture, box)
        if args.points:  # the last 12 poses with their picture's time: the late live picture takes the nearest
            skeletons[0] = {**skeletons[0], track: (skeletons[0].get(track, ()) + ((at, landmarks),))[-12:]}
        return landmarks

    def draw(picture: np.ndarray, overlay: tuple, now: float | None = None, after: tuple | None = None) -> np.ndarray:
        """picture with overlay's people; now = the picture's time, after = the analysis that followed it, if known."""
        found, colours, texts, seen_at, speed = overlay
        boxes = found.xyxy
        if after is not None and len(boxes):
            # Between two analyses: each person's box slides from the one to the other.
            share = (now - seen_at) / (after[3] - seen_at)
            to = dict(zip(after[0].tracker_id.tolist(), after[0].xyxy))
            boxes = np.array([box + (to.get(i, box) - box) * share for i, box in zip(found.tracker_id.tolist(), boxes)])
        elif now is not None and len(boxes):
            # The picture is newer than the boxes (owner, 2026-12-22: "the box runs behind the person"): move each
            # box on by its own speed. Capped: a person who stopped must not get a box that keeps walking.
            boxes = boxes + speed * min(max(now - seen_at, 0.0), LEAD_MAX_S)
        # The painted zone is not drawn: the owner wants the plain camera picture with only the people marked.
        view = draw_people(picture.copy(), boxes, colours, texts)
        for seen in skeletons[0].values():
            # shortcut: the nearest pose in time (10 a second), not a blend of two; blend if the points still jump
            points = min(seen, key=lambda p: abs(p[0] - now))[1] if now is not None else seen[-1][1]
            if points:
                draw_pose(view, points)
        return view

    write_live = LiveWriter(args.live).write if args.live else None
    box_log = BoxWriter(args.boxes) if args.boxes else None

    # Live stream: the monitor's picture comes from its own thread, the newest camera frame with the boxes of the
    # last analysed one. Written only after each analysis (0.1-0.6 s a frame, less with 9 cameras) it jumped.
    overlay: list = [None]
    smooth = bool(args.live) and isinstance(cap, LiveCapture)

    history: deque = deque(maxlen=8)  # the last analyses' overlays, for the late live picture

    def live_loop() -> None:
        seen = 0
        late: deque = deque()  # (arrival s, picture), each shown LIVE_DELAY_S later
        while cap.isOpened():
            with cap.cond:  # every camera frame once, as it arrives: the monitor moves like the stream itself
                cap.cond.wait_for(lambda: cap.seq != seen or not cap.alive, 1)
                fresh, seen, picture = cap.seq != seen, cap.seq, cap.frame
            if fresh and picture is not None:
                late.append((clock(), picture))
            while late and late[0][0] <= clock() - LIVE_DELAY_S:
                at, picture = late.popleft()
                known = list(history)
                before = [o for o in known if o[3] <= at]
                after = [o for o in known if o[3] > at]
                if before:  # no analysis after it yet (slow PC): the old guess by speed
                    write_live(draw(picture, before[-1], at, after[0] if after else None))
                elif after:
                    write_live(draw(picture, after[0], at))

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
        found_now = sv.Detections.empty()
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
            # Each painted part by itself (the desk is not the table across the room): how it looks after a visit
            # against before it. Any detection counts: the tracker confirms a runner only once he is past.
            if not parts:
                for ring in rings:
                    mask = np.zeros((height, width), np.uint8)
                    cv2.fillPoly(mask, [ring], 1)
                    parts.append({"box": (*ring.min(axis=0), *ring.max(axis=0)), "visit": None, "quiet": deque(maxlen=3),
                                  "mask": cv2.resize(mask, proof.now.shape[::-1], interpolation=cv2.INTER_NEAREST) > 0})
            for number, part in enumerate(parts, 1):
                visit = part["visit"]
                if any(overlaps(box, part["box"]) for box in (*found_now.xyxy, *detections.xyxy)):
                    part["visit"] = [visit[0] if visit else t, t]
                elif visit and t - visit[1] >= SNATCH_SETTLE_S:
                    if not part["quiet"]:
                        visits.append((visit[0], visit[1], "unsure", number))  # no picture from before: somebody was there from the start
                    else:
                        def differ(a: np.ndarray, b: np.ndarray) -> tuple[int, int]:
                            """Pixels of this part lighter / darker in b than in a, less the median, as shelf_proof.py."""
                            d = (b.astype(np.int16) - a)[part["mask"]]
                            d = d - int(np.median(d))
                            return int((d > DIFF).sum()), int((d < -DIFF).sum())

                        lighter, darker = differ(part["quiet"][0], proof.now)
                        # Moving before or after = a person the detector does not see is standing there (the man at
                        # the table by the lockers, 2026-12-22 15:59, read as a snatch): that is no changed shelf.
                        moving = sum(differ(part["quiet"][0], part["quiet"][-1])) + sum(differ(part["last"], proof.now))
                        stay, total = round(visit[1] - visit[0], 2), lighter + darker
                        # moving: the two real snatches 0; a man leaving the table unseen 87, 285.
                        kind = ("unsure" if moving >= 30 or total > SNATCH_MOST * int(part["mask"].sum()) else "same" if total < TAKEN_PIXELS
                                else "taken" if min(lighter, darker) <= TAKEN_ONE_WAY * max(lighter, darker) else "moved")
                        visits.append((visit[0], visit[1], kind, number))
                        took = kind == "taken" and stay <= SNATCH_S and total >= SNATCH_PIXELS
                        if kind == "taken" and not took:
                            taken.append((visit[0], visit[1], number))
                        # Every visit goes to the log (shelf_visit); camera_monitor.py lists the "taken" ones.
                        at = emit({"t": visit[0], "event": "theft" if took else "shelf_visit", **({"signals": ["snatch"], "score": 10} if took else {}),
                                   "part": number, "kind": kind, "stay_s": stay, "lighter": lighter, "darker": darker, "moving": moving}, args.clip_start)
                        if took and not args.no_alerts:
                            notify((f"Камер {args.camera}: " if args.camera else "") + f"{at} Бараа шүүрч аваад гарсан", popup=False)
                    part["visit"] = None
                    part["quiet"].clear()
                elif not visit:
                    # shortcut: the look 2 analysed frames back, so a person the detector missed for 2 frames is not
                    # in it; a longer miss right at the shelf reads as a change. Keep more if that gives false alerts.
                    part["quiet"].append(proof.now)
                part["last"] = proof.now  # the analysed frame before, for "moving"
            # A theft by the rules waits for the visit it happened in to be judged above (owner, 2026-12-22: the old
            # check of the spot round the hand let "read it and put it back" through twice and dropped a real one).
            for number, part in enumerate(parts, 1):
                there = [int(track) for track, box in zip(detections.tracker_id, detections.xyxy) if overlaps(box, part["box"])]
                if len(there) >= 2:
                    crowd_s[number] = t
                for track in there:
                    been_at.setdefault(track, {})[number] = t
            been_at = {k: v for k, v in been_at.items() if t - max(v.values()) <= 60}
            still = []
            for track, at_s, hit, detail, spots in waiting:
                # Only visits since this person's own first pick: #18's "taken" 5 s before #19 came let #19's
                # "read it and put it back" through as a theft (2026-12-22 16:56:41).
                since = min((at for at, _ in picks.get(track, [])), default=at_s)
                own = {n for n, at in been_at.get(track, {}).items() if at >= at_s - 10} or set(range(1, len(parts) + 1))
                kinds = {kind for first, last, kind, n in visits if first <= at_s <= last + 30 and last >= since and n in own}
                is_open = any(parts[n - 1]["visit"] and parts[n - 1]["visit"][0] <= at_s for n in own)
                is_crowd = any(crowd_s.get(n, -1e9) >= at_s for n in own)
                if is_open and t - at_s <= (CROWD_WAIT_S if is_crowd else VERIFY_WAIT_S):
                    still.append((track, at_s, hit, detail, spots))
                elif kinds and kinds <= {"same", "moved"} and not is_open:
                    emit({"t": t, "track": track, "event": "theft_dropped", "score": hit["score"],
                          "reason": "put back" if "moved" in kinds else "shelf unchanged"}, args.clip_start)
                else:  # taken, unsure, never left or never seen at a part: a false alert is better than a missed theft
                    theft(track, at_s, hit, detail, t, [proof.signs(kept) for kept in spots])
            waiting = still
            # An item gone from a part and a hand at a pocket / chest during that visit or just after it = theft
            # (owner, 2026-12-22 16:37, 16:41: the phone off the desk into the right pocket; the shelf read +280/-0
            # and the pose "hand_in_pocket", but the rules had lost the hand's "holding" and gave no points).
            # shortcut: any person's hand counts, and a hand resting in a pocket while the other takes an item too;
            # tie the hand to the item's spot if honest customers get these alerts.
            for first, last, number in taken:
                # The hiding hand's owner must have picked at the shelf during that visit: #19 walked in with a hand
                # in his pocket 5 s after #18's visit and was a thief on touching the shelf (2026-12-22 16:56:30).
                hit = next(((at_s, track) for at_s, track in hides if first <= at_s <= last + HIDE_AFTER_S
                            and any(first <= at <= last for at, _ in picks.get(track, []))), None)
                if hit and t - alerted.get(hit[1], -ALERT_GAP_S) >= ALERT_GAP_S:
                    flagged[hit[1]] = t + FLAG_S
                    at = emit({"t": hit[0], "track": hit[1], "event": "theft", "score": 10, "signals": ["shelf_taken", "hand_hidden"],
                               "part": number}, args.clip_start)
                    alert(hit[1], t, f"{at} Хулгай: тавиураас бараа аваад халаас / цээж рүүгээ хийсэн (#{hit[1]})")
            taken = [v for v in taken if t <= v[1] + HIDE_AFTER_S
                     and not any(v[0] <= at_s <= v[1] + HIDE_AFTER_S for at_s, _ in hides)]
            picks ={k: kept for k, v in picks.items() if (kept := [p for p in v if t - p[0] <= 30])}

        # Pose only for people at the shelf or still holding an item: the pose model is the costly part.
        watched = {}
        for track, box in zip(detections.tracker_id, detections.xyxy):
            track = int(track)
            hands = people.get(track, ({}, t))[0]
            if overlaps(box, shelf_box):
                at_shelf_s[track] = t
            recent = actions is not None and t - at_shelf_s.get(track, -1e9) <= ACTION_AFTER_SHELF_S
            if not overlaps(box, shelf_box) and not recent and all(h.phase != "holding" for h in hands.values()):
                continue
            landmarks = find_pose(track, frame, box, started if clock else t)  # live: t is after the detector's time
            hands, events = step_person(hands, landmarks, shelf, t * 1000, rules)
            people[track] = (hands, t)
            # --quick: counted only by the "item gone from the shelf" check below, never as points by itself. Chest
            # only: a swinging arm passes the pocket for a picture, not the chest.
            if args.quick and any(h.phase == "holding" and h.zone == "chest" for h in hands.values()) \
                    and not (hides and hides[-1][1] == track and t - hides[-1][0] < 1):
                hides.append((t, track))
            for side, event in events:
                emit({"t": t, "track": track, "event": event, "hand": side}, args.clip_start)
                if event == "hand_in_pocket" or event.startswith("suspicious:"):
                    hides.append((t, track))
                signal = signal_from_event(event)
                if proof and event == "picked" and (point := hand_point(landmarks, side, rules)):
                    picks.setdefault(track, []).append((t, proof.before(point)))
                if signal:
                    place = f" · бараагаа {PLACE_TEXT[event.split(':')[1]]} хийсэн" if event.startswith("suspicious:") else ""
                    if gate and signal == "shelf_to_conceal":
                        held.setdefault(track, (t, place))
                    else:
                        add_signal(track, t, signal, place)
            if actions:
                # After the rules, so the model's alert can name the zone a hand is in (pocket / chest / bag).
                watched[track] = (box, tuple(hand.zone for hand in hands.values()))
                ask_model(track, t, landmarks, watched[track][1])
                if gate and (actions.prob(track) or 0) >= gate:
                    model_high[track] = t
        for track, (at_s, place) in list(held.items()):
            if at_s - model_high.get(track, -1e9) <= GATE_BEFORE_S:  # model_high only grows: also true once it agrees later
                add_signal(track, t, "shelf_to_conceal", place)
            elif t - at_s <= GATE_AFTER_S:
                continue
            else:
                emit({"t": t, "track": track, "event": "conceal_dropped", "reason": f"model under {gate}"}, args.clip_start)
            del held[track]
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
            speed = np.zeros((len(ids), 4))
            for k, i in enumerate(ids):
                if i in last_box and 0 < started - last_box[i][1] < 1:
                    speed[k] = (detections.xyxy[k] - last_box[i][0]) / (started - last_box[i][1])
            last_box = {i: (detections.xyxy[k].copy(), started) for k, i in enumerate(ids)}
            skeletons[0] = {k: v for k, v in skeletons[0].items() if k in watched}
            overlay[0] = (detections, colours, texts, started, speed)
            history.append(overlay[0])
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
                    ask_model(track, at_s, find_pose(track, between, box, at_s), zones)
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
                    ask_model(track, at_s, find_pose(track, between, box, at_s), zones)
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
