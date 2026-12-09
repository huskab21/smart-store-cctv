"""Smallest vision prototype: person detection + ByteTrack + a shelf PolygonZone.

Sized for one small shop (30-100 m2, 5-10 people). Reads an RTSP stream or a video
file and prints one JSON line each time a tracked person enters or leaves the shelf zone.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import psutil
import supervision as sv
from trackers import ByteTrackTracker

from alerts import notify
from detector import MotionGate, detect_people, load_detector
from faces import FaceWatch
from poses import PoseFinder
from rules import Rules, step_person

DEFAULT_MODEL = Path(__file__).parent / "models" / "rfdetr-nano.xml"
# DVRs over UDP drop packets and the frames smear; TCP is slower to start but clean.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")


PLACE_TEXT = {"pocket": "халаасандаа", "chest": "хувцасныхаа дотор", "bag": "цүнхэндээ"}
FORGET_S = 10  # a track unseen this long loses its hand state


def overlaps(box: np.ndarray, area: tuple[float, float, float, float]) -> bool:
    return box[0] < area[2] and box[2] > area[0] and box[1] < area[3] and box[3] > area[1]


def emit(event: dict, clip_start: datetime | None = None) -> str:
    """One JSON line per event; "at" is the DVR's time (clip start + t for a cloud clip, else wall time). Returns "at"."""
    at = (clip_start + timedelta(seconds=event["t"])).strftime("%Y-%m-%d %H:%M:%S") if clip_start else time.strftime("%Y-%m-%d %H:%M:%S")
    print(json.dumps({"at": at, **event}), flush=True)
    return at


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
    ap.add_argument("source", help="rtsp://... URL or a video file path")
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
    args = ap.parse_args()
    if not args.model.exists():
        print(f"model not found: {args.model} (run export_model.py on the team PC)", file=sys.stderr)
        return 1
    lower_priority()
    try:
        faces = FaceWatch(args.watchlist, args.face_match) if args.watchlist else None
    except (OSError, ValueError) as err:
        print(f"bad --watchlist: {err}", file=sys.stderr)
        return 1

    cap = cv2.VideoCapture(args.source)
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
    model = load_detector(args.model, args.device, args.threads)
    motion = MotionGate()
    step = max(1, round(fps / args.rate))  # analyse every step-th source frame
    tracker = ByteTrackTracker(frame_rate=fps / step)
    # Centre, not feet: the camera looks down at the shelf, so feet rarely fall inside its outline.
    zone = sv.PolygonZone(polygon, triggering_anchors=(sv.Position.CENTER,))
    box_annotator, label_annotator = sv.BoxAnnotator(), sv.LabelAnnotator()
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

    # The loop ends when the stream drops; windows/run.bat restarts the script, which reconnects.
    while ok:
        # Empty, still shop: skip the model. While anyone is tracked keep running it, a still shopper must not vanish.
        if motion.moved(frame) or len(detections):
            detections = tracker.update(detect_people(model, frame, args.conf))
            detections = detections[detections.tracker_id >= 0]  # -1 = not yet confirmed
        in_zone = zone.trigger(detections)
        t = round(index / fps, 2)
        for track in sorted(int(t_id) for t_id, hit in zip(detections.tracker_id, in_zone) if hit):
            if track not in last_inside:
                emit({"t": t, "track": track, "event": "enter"}, args.clip_start)
            last_inside[track] = index
        for track in [k for k, seen in last_inside.items() if index - seen > leave_after]:
            emit({"t": t, "track": track, "event": "leave"}, args.clip_start)
            del last_inside[track]

        # Pose only for people at the shelf or still holding an item: the pose model is the costly part.
        for track, box in zip(detections.tracker_id, detections.xyxy):
            track = int(track)
            hands = people.get(track, ({}, t))[0]
            if not overlaps(box, shelf_box) and all(h.phase != "holding" for h in hands.values()):
                continue
            hands, events = step_person(hands, poses.find(frame, box), shelf, t * 1000, rules)
            people[track] = (hands, t)
            for side, event in events:
                at = emit({"t": t, "track": track, "event": event, "hand": side}, args.clip_start)
                if event.startswith("suspicious:"):
                    notify(f"{at} Сэжигтэй: бараагаа {PLACE_TEXT[event.split(':')[1]]} хийлээ (#{track})")
        people = {k: v for k, v in people.items() if t - v[1] <= FORGET_S}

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

        if args.show:
            view = sv.draw_polygon(frame.copy(), polygon, sv.Color.RED)
            view = box_annotator.annotate(view, detections)
            view = label_annotator.annotate(view, detections, [f"#{t}" for t in detections.tracker_id])
            cv2.imshow("vision", view)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
        for _ in range(step - 1):
            cap.grab()  # grab() skips a frame without decoding it, so skipping is cheap
        ok, frame = cap.read()
        index += step

    cap.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
