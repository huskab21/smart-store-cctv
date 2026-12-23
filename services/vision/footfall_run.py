"""Count people crossing a line on one camera, and how many it sees right now. Separate from detect.py (theft).

    python footfall_run.py rtsp://... --camera door --role entrance --line 0.1,0.7,0.9,0.7
    python footfall_run.py clip.mp4 --camera floor3 --role floor --line 0.5,0.2,0.5,0.9 --out footfall

Writes footfall/footfall-YYYY-MM.jsonl and footfall/now-<camera>.json (footfall.py); footfall_report.py and
dashboard.py read them. Which way is "in" depends on how the line is drawn: walk through once and use --swap if
it reads "out".
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2

from detect import DEFAULT_MODEL
from detector import detect_people, load_detector
from footfall import ROLES, EventLog, crossings, make_tracker, parse_line
from screen_source import open_source

APP = Path(__file__).parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="rtsp://... URL, a video file, 0 for this PC's webcam, or screen")
    ap.add_argument("--camera", required=True, help="plain name kept in every row, e.g. door or floor3")
    ap.add_argument("--role", required=True, choices=ROLES, help="entrance: counts as shop entries; floor: crossings only")
    ap.add_argument("--line", required=True, help="x1,y1,x2,y2 as shares of the picture 0..1")
    ap.add_argument("--swap", action="store_true", help="swap in and out")
    ap.add_argument("--out", type=Path, default=APP / "footfall", help="folder for the counts")
    ap.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="person detector, OpenVINO IR")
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

    cap = open_source(args.source)
    ok, frame = cap.read()
    if not ok:
        print(f"cannot read video from {args.source}", file=sys.stderr)
        return 1
    try:
        line = parse_line(args.line, frame.shape[1], frame.shape[0])
    except ValueError as err:
        print(f"bad --line: {err}", file=sys.stderr)
        return 1

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    step = max(1, round(fps / args.rate))
    tracker = make_tracker(fps / step, args.conf)
    model = load_detector(args.model, args.device, args.threads)
    index, last_now = 0, 0.0
    while ok:
        if index % step == 0:
            # Every analysed frame, no motion gate: a person standing still must stay in "visible now".
            people = tracker.update(detect_people(model, frame, args.conf))
            people = people[people.tracker_id >= 0]
            now = time.time()
            for _, direction in crossings(line, people, args.swap):
                log.crossing(datetime.now(), direction)
            if now - last_now >= 1:
                log.now(datetime.now(), len(people))
                last_now = now
        ok, frame = cap.read()
        index += 1
    log.now(datetime.now(), 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
