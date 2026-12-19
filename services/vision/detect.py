"""Smallest vision prototype: person detection + ByteTrack + a shelf PolygonZone.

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

from action_watch import ActionWatch
from alerts import notify
from detector import MotionGate, detect_people, load_detector
from faces import FaceWatch
from labels import FLAG_S, annotators, person_label

ALERT_GAP_S = 60.0  # seconds between two alerts about the same person
from poses import PoseFinder
from rules import Rules, step_person
from score import ScoreState, signal_from_event, step_score, theft_text
from screen_source import LiveCapture, open_source

DEFAULT_MODEL = Path(__file__).parent / "models" / "rfdetr-nano.xml"
# The action model, first one found: copied next to the detector (shop PC), fresh from train.py, the browser demo's.
ROOT = Path(__file__).resolve().parents[2]
LIVE_FPS = 10  # --live pictures a second on a live stream, however slow the analysis is
ACTION_MODELS = (Path(__file__).parent / "models" / "actions.json", ROOT / "data" / "models" / "actions.json",
                 ROOT / "landing" / "demo" / "action-model.json")
# DVRs over UDP drop packets and the frames smear; TCP is slower to start but clean.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")


PLACE_TEXT = {"pocket": "халаасандаа", "chest": "хувцасныхаа дотор", "bag": "цүнхэндээ", "walkout": "төлбөргүй гарсан"}
HIDDEN_TEXT = "нуусан"  # the model saw a hiding movement but no hand was in a pocket / chest / bag zone
FORGET_S = 10  # a track unseen this long loses its hand state
ACTION_AFTER_SHELF_S = 5  # with --actions, keep reading poses this long after a person was at the shelf


def overlaps(box: np.ndarray, area: tuple[float, float, float, float]) -> bool:
    return box[0] < area[2] and box[2] > area[0] and box[1] < area[3] and box[3] > area[1]


CAMERA = ""  # --camera: put in every event line, so one log can hold several cameras


def emit(event: dict, clip_start: datetime | None = None) -> str:
    """One JSON line per event; "at" is the DVR's time (clip start + t for a cloud clip, else wall time). Returns "at"."""
    at = (clip_start + timedelta(seconds=event["t"])).strftime("%Y-%m-%d %H:%M:%S") if clip_start else time.strftime("%Y-%m-%d %H:%M:%S")
    print(json.dumps({"at": at, **({"cam": CAMERA} if CAMERA else {}), **event}), flush=True)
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


def parse_zone(text: str, width: int, height: int) -> np.ndarray:
    """Zone as the demo stores it: [{"x":0..1,"y":0..1}, ...], 3+ corners. Returns pixel corners."""
    points = json.loads(text)
    if not isinstance(points, list) or len(points) < 3:
        raise ValueError("zone needs 3 or more corners")
    corners = []
    for p in points:
        x, y = float(p["x"]), float(p["y"])
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise ValueError("zone corners must be normalised 0..1")
        corners.append([round(x * width), round(y * height)])
    return np.array(corners, dtype=np.int32)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="rtsp://... URL, a video file path, 0 for this PC's webcam, or screen / screen:left / screen:X,Y,W,H")
    ap.add_argument("--zone", required=True, help='shelf outline as JSON or a .json file from pick_zone.py, e.g. \'[{"x":0.2,"y":0.3},...]\'')
    ap.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="OpenVINO IR from export_model.py")
    ap.add_argument("--device", default="CPU", help="OpenVINO device: CPU, GPU (Intel iGPU) or AUTO")
    ap.add_argument("--threads", type=int, default=2, help="CPU threads for the model")
    ap.add_argument("--conf", type=float, default=0.4, help="min person confidence")
    # Defaults sized for a shop's cash-register PC (weak CPU, no GPU).
    ap.add_argument("--rate", type=float, default=5, help="frames analysed per second; the rest are skipped")
    ap.add_argument("--show", action="store_true", help="open a window with boxes and the zone")
    ap.add_argument("--watchlist", type=Path, help="folder of face photos (<name>.jpg) to recognise")
    ap.add_argument("--clip-start", type=datetime.fromisoformat, help="DVR time of the clip's first frame, e.g. 2026-12-09T14:03:05 (cloud clips)")
    ap.add_argument("--face-match", type=float, default=0.363, help="min face similarity 0..1 (SFace authors' value) for a watchlist hit")
    ap.add_argument("--actions", type=Path, default=next((p for p in ACTION_MODELS if p.exists()), None),
                    help="action model from train.py: actions.json, or an older actions-<name>.joblib; alerts as model:<place>. "
                         "Default: models/actions.json, else data/models/actions.json, else the browser demo's model")
    ap.add_argument("--no-actions", action="store_true", help="rules only: do not load an action model")
    ap.add_argument("--fisheye", action="store_true", help="ceiling 360° camera: unwrap the circle into upright strips first")
    ap.add_argument("--actions-min", type=float, help="min model probability 0..1 for a model alert (default: the bar saved in the model file)")
    ap.add_argument("--camera", default="", help="camera name put in every event line and alert, e.g. 5 (multi_cam.py sets it)")
    ap.add_argument("--no-alerts", action="store_true", help="log only: no popup or Telegram for thefts (multi_cam.py sets it "
                    "while alerts_off.txt exists); the events still go to the log and camera_monitor.py")
    ap.add_argument("--live", type=Path, help="write the labelled picture of each analysed frame to this .jpg "
                    "(the --show view without a window; camera_monitor.py shows them)")
    ap.add_argument("--pose-rate", type=float, default=10, help="poses per second for the action model, read in each watched person's "
                    "last box between analysed frames (the model learnt from 10 a second); 0 = only on analysed frames")
    args = ap.parse_args()
    global CAMERA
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
        polygon = parse_zone(zone_text, frame.shape[1], frame.shape[0])
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f"bad --zone: {err}", file=sys.stderr)
        return 1

    # Frame index / fps is the clip clock (RTSP with no fps falls back to 25); emit() adds wall time for live runs.
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    clock = getattr(cap, "clock", None)  # LiveCapture: seconds since the stream opened
    model = load_detector(args.model, args.device, args.threads)
    motion = MotionGate()
    step = max(1, round(fps / args.rate))  # analyse every step-th source frame
    tracker = ByteTrackTracker(frame_rate=fps / step)
    # Centre, not feet: the camera looks down at the shelf, so feet rarely fall inside its outline.
    zone = sv.PolygonZone(polygon, triggering_anchors=(sv.Position.CENTER,))
    box_annotator, label_annotator, cyrillic = annotators()
    leave_after = round(fps * 0.5)  # out of the zone this many frames => "leave"; stops flicker on the border
    detections = sv.Detections.empty()
    last_inside: dict = {}  # track id -> last frame index it was inside
    face_tried: dict = {}  # track id -> last frame index its face was checked; -1 once matched
    index = 0
    poses = PoseFinder()
    height, width = frame.shape[:2]
    shelf = [(x / width, y / height) for x, y in polygon.tolist()]
    shelf_box = (*polygon.min(axis=0), *polygon.max(axis=0))
    # At 5 frames/s one missed pose is 200 ms: the grace must cover at least one frame gap.
    rules = Rules(aspect=width / height, drop_grace_ms=max(200, 1500 / args.rate))
    people: dict = {}  # track id -> (hands, last seen s)
    at_shelf_s: dict = {}  # track id -> last time (s) its box touched the shelf, for --actions
    flagged: dict = {}  # track id -> time (s) until its label stays «Сэжигтэй» in the --show window
    watched: dict = {}  # track id -> (box, hand zones) of the people the action model follows on this analysed frame
    between_poses = between_frames(step, fps, args.pose_rate) if actions else set()
    if actions:
        actions.aspect = width / height

    alerted: dict = {}  # track id -> time (s) of its last popup / Telegram message
    scores: dict = {}  # track id -> ScoreState (score.py): only 10+ points in 30 s is theft and alerts

    def alert(track: int, at_s: float, text: str) -> None:
        """One alert per person a minute: every event still goes to the log, but a stack of popups helps nobody."""
        if args.no_alerts:
            return
        if at_s - alerted.get(track, -ALERT_GAP_S) >= ALERT_GAP_S:
            alerted[track] = at_s
            notify(f"Камер {args.camera}: {text}" if args.camera else text)

    def add_signal(track: int, at_s: float, signal: str, detail: str = "") -> None:
        """Adds a signal's points; a rule or model event under 10 points only goes to the log, never as theft."""
        state, score, hit = step_score(scores.get(track, ScoreState()), [signal], at_s * 1000)
        scores[track] = state
        if hit:
            flagged[track] = at_s + FLAG_S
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
        found, colours, texts = overlay
        view = sv.draw_polygon(picture.copy(), polygon, sv.Color.RED)
        view = box_annotator.annotate(view, found, custom_color_lookup=colours)
        return label_annotator.annotate(view, found, texts, custom_color_lookup=colours)

    def write_live(view: np.ndarray) -> None:
        ok_jpg, jpg = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok_jpg:
            tmp = args.live.with_suffix(".tmp")
            tmp.write_bytes(jpg.tobytes())
            try:
                os.replace(tmp, args.live)  # one rename: the monitor never reads half a picture
            except OSError:
                pass  # the monitor has it open this instant: the next frame goes

    # Live stream: the monitor's picture comes from its own thread, the newest camera frame with the boxes of the
    # last analysed one. Written only after each analysis (0.1-0.6 s a frame, less with 9 cameras) it jumped.
    overlay: list = [None]
    smooth = bool(args.live) and isinstance(cap, LiveCapture)

    def live_loop() -> None:
        while cap.isOpened():
            if overlay[0] is not None and cap.frame is not None:
                write_live(draw(cap.frame, overlay[0]))
            time.sleep(1 / LIVE_FPS)

    if smooth:
        threading.Thread(target=live_loop, daemon=True).start()

    # The loop ends when the stream drops; windows/run.bat restarts the script, which reconnects.
    while ok:
        started = clock() if clock else 0.0  # live: the next analysis is due 1 / --rate after this one *started*
        # Empty, still shop: skip the model. While anyone is tracked keep running it, a still shopper must not vanish.
        if motion.moved(frame) or len(detections):
            detections = tracker.update(detect_people(model, frame, args.conf))
            detections = detections[detections.tracker_id >= 0]  # -1 = not yet confirmed
        in_zone = zone.trigger(detections)
        # Live stream: the real clock (frames are skipped when the PC is slow); a file: frame index / fps.
        t = round(clock(), 2) if clock else round(index / fps, 2)
        for track in sorted(int(t_id) for t_id, hit in zip(detections.tracker_id, in_zone) if hit):
            if track not in last_inside:
                emit({"t": t, "track": track, "event": "enter"}, args.clip_start)
            last_inside[track] = index
        for track in [k for k, seen in last_inside.items() if index - seen > leave_after]:
            emit({"t": t, "track": track, "event": "leave"}, args.clip_start)
            del last_inside[track]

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
            landmarks = poses.find(frame, box)
            hands, events = step_person(hands, landmarks, shelf, t * 1000, rules)
            people[track] = (hands, t)
            for side, event in events:
                emit({"t": t, "track": track, "event": event, "hand": side}, args.clip_start)
                signal = signal_from_event(event)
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
                     + (f" · оноо {sum(e[1] for e in scores[i].entries)}" if i in scores and cyrillic else "") for i in ids]
            overlay[0] = (detections, colours, texts)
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

    cap.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
