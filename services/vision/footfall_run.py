"""Count people crossing a line on one camera, and how many it sees right now. Separate from detect.py (theft).

    python footfall_run.py rtsp://... --camera door --role entrance --line 0.1,0.7,0.9,0.7
    python footfall_run.py rtsp://... --camera hall --role floor       # no line: visible now + people passed only
    python footfall_run.py clip.mp4 --camera floor3 --role floor --line 0.5,0.2,0.5,0.9 --out footfall

Writes footfall/footfall-YYYY-MM.jsonl and footfall/now-<camera>.json (footfall.py); footfall_report.py and
dashboard.py read them. Which way is "in" depends on how the line is drawn: walk through once and use --swap if
it reads "out". Perceived gender runs only when models/age-gender-recognition-retail-0013.xml exists.
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from detect import DEFAULT_MODEL
from detector import detect_people, load_detector
from footfall import ROLES, EventLog, GenderVotes, Passers, crossings, make_tracker, parse_line
from gender import MODEL_NAME, load_gender
from screen_source import open_source

APP = Path(__file__).parent
FACE_EVERY_S = 1.0  # one face read per person a second: enough votes before a walker reaches the line


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="rtsp://... URL, a video file, 0 for this PC's webcam, or screen")
    ap.add_argument("--camera", required=True, help="plain name kept in every row, e.g. door or floor3")
    ap.add_argument("--role", required=True, choices=ROLES, help="entrance: counts as shop entries; floor: crossings only")
    ap.add_argument("--line", help="x1,y1,x2,y2 as shares of the picture 0..1; leave out to skip in / out counts")
    ap.add_argument("--swap", action="store_true", help="swap in and out")
    ap.add_argument("--out", type=Path, default=APP / "footfall", help="folder for the counts")
    ap.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="person detector, OpenVINO IR")
    ap.add_argument("--gender-model", type=Path, default=APP / "models" / MODEL_NAME)
    ap.add_argument("--no-gender", action="store_true", help="count only, every crossing 'unknown'")
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--conf", type=float, default=0.4, help="min person confidence")
    ap.add_argument("--rate", type=float, default=5, help="frames analysed per second")
    args = ap.parse_args()

    if not args.model.exists():
        print(f"model not found: {args.model} (copy models/ from smart-store-data)", file=sys.stderr)
        return 1
    try:
        log = EventLog(args.out, args.camera, args.role)
    except ValueError as err:
        print(f"bad --camera / --role: {err}", file=sys.stderr)
        return 1
    p_male = None if args.no_gender else load_gender(args.gender_model, args.device)
    face_detector = None
    if p_male:
        import faces

        face_detector, _ = faces.load_models()
    else:
        print("gender off: every crossing is written as 'unknown'", file=sys.stderr)

    cap = open_source(args.source)
    ok, frame = cap.read()
    if not ok:
        print(f"cannot read video from {args.source}", file=sys.stderr)
        return 1
    try:
        line = parse_line(args.line, frame.shape[1], frame.shape[0]) if args.line else None
    except ValueError as err:
        print(f"bad --line: {err}", file=sys.stderr)
        return 1

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    step = max(1, round(fps / args.rate))
    tracker = make_tracker(fps / step, args.conf)
    model = load_detector(args.model, args.device, args.threads)
    votes = GenderVotes()
    passers = Passers()
    face_read: dict[int, float] = {}  # track id -> last time (s) its face was read
    index, last_now = 0, 0.0
    while ok:
        if index % step == 0:
            # Every analysed frame, no motion gate: a person standing still must stay in "visible now".
            people = tracker.update(detect_people(model, frame, args.conf))
            people = people[people.tracker_id >= 0]
            now = time.time()
            passers.see(people.tracker_id, now)
            if p_male:
                read_faces(frame, people, face_detector, p_male, votes, face_read, now)
            for track, direction in crossings(line, people, args.swap) if line else []:
                log.crossing(datetime.now(), direction, votes.answer(track) if direction == "in" else "unknown")
            if now - last_now >= 1:
                log.now(datetime.now(), [votes.answer(int(t)) for t in people.tracker_id])
                last_now = now
                for track in passers.gone(now):
                    log.crossing(datetime.now(), "passed", votes.answer(track))
                kept = set(passers.last)  # keep a track's face reads until it is written as passed
                for track in [t for t in face_read if t not in kept]:
                    face_read.pop(track)
                votes.forget(kept)
        ok, frame = cap.read()
        index += 1
    for track in passers.gone(float("inf")):
        log.crossing(datetime.now(), "passed", votes.answer(track))
    log.now(datetime.now(), [])
    return 0


def read_faces(frame, people, face_detector, p_male, votes: GenderVotes, face_read: dict, now: float) -> None:
    """One quality-checked face read per person a second (faces.find_face drops small, blurred and side faces)."""
    import faces

    for track, (x1, y1, x2, y2) in zip(people.tracker_id, np.clip(people.xyxy.astype(int), 0, None)):
        track = int(track)
        if now - face_read.get(track, 0) < FACE_EVERY_S or x2 <= x1 or y2 <= y1:
            continue
        face_read[track] = now
        head = frame[y1 : y1 + max((y2 - y1) // 2, 1), x1:x2]
        row = faces.find_face(face_detector, head)
        if row is None:
            continue
        fx, fy, fw, fh = np.maximum(row[:4], 0).astype(int)
        crop = head[fy : fy + fh, fx : fx + fw]
        if crop.size:
            votes.add(track, p_male(crop))  # only the number is kept, never the crop


if __name__ == "__main__":
    sys.exit(main())
