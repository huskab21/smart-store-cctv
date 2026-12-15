"""Measure one clip: people found, track ids, speed per frame and usable faces.

Same settings as detect.py (5 frames/s, 2 threads, face check once a second per person),
so two machines running it on the same clip get comparable numbers.

    .venv/bin/python measure.py ../../data/samples/store-a.mp4 --save ../../data/out/store-a
"""

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from trackers import ByteTrackTracker

import faces
from detect import DEFAULT_MODEL
from detector import detect_people, load_detector


def suggest_rate(p95_ms: float) -> int:
    """Frames/s a PC can keep up with, 1-5 (detect.py's default).

    shortcut: 1.5x headroom guesses the pose model and decoding cost that measure.py does not time; time detect.py itself if alerts lag.
    """
    return max(1, min(5, int(1000 / (p95_ms * 1.5))))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="video file or rtsp:// URL")
    ap.add_argument("--rate", type=float, default=5, help="frames analysed per second")
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--seconds", type=float, help="stop after this many seconds of video (needed for a live camera)")
    ap.add_argument("--save", type=Path, help="folder for found face crops and one frame with boxes")
    args = ap.parse_args()

    cap = cv2.VideoCapture(str(args.video))
    if not cap.isOpened():
        print(f"cannot read video {args.video}", file=sys.stderr)
        return 1
    model = load_detector(DEFAULT_MODEL, "CPU", args.threads)
    face_detector, _ = faces.load_models()
    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    step = max(1, round(fps / args.rate))
    tracker = ByteTrackTracker(frame_rate=fps / step)
    counts: list[int] = []
    times_ms: list[float] = []
    track_ids: set[int] = set()
    face_tracks: set[int] = set()
    index = saved = 0
    while True:
        ok, frame = cap.read()
        if not ok or (args.seconds and index >= args.seconds * fps):
            break
        if index % step == 0:
            start = time.perf_counter()
            found = tracker.update(detect_people(model, frame, 0.4))
            times_ms.append((time.perf_counter() - start) * 1000)
            found = found[found.tracker_id >= 0]
            counts.append(len(found))
            track_ids.update(int(t) for t in found.tracker_id)
            if index % round(fps) == 0:
                for track, (x1, y1, x2, y2) in zip(found.tracker_id, np.clip(found.xyxy.astype(int), 0, None)):
                    head = frame[y1 : y1 + max((y2 - y1) // 2, 1), x1:x2]
                    face = faces.find_face(face_detector, head) if x2 > x1 and y2 > y1 else None
                    if face is None:
                        continue
                    face_tracks.add(int(track))
                    if args.save and saved < 20:
                        fx, fy, fw, fh = np.maximum(face[:4], 0).astype(int)
                        cv2.imwrite(str(args.save / f"face-{saved}.jpg"), head[fy : fy + fh, fx : fx + fw])
                        saved += 1
            if args.save and len(counts) == 50:
                view = frame.copy()
                for track, box in zip(found.tracker_id, found.xyxy.astype(int)):
                    cv2.rectangle(view, tuple(box[:2]), tuple(box[2:]), (0, 255, 0), 2)
                    cv2.putText(view, f"#{track}", tuple(box[:2]), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                cv2.imwrite(str(args.save / "boxes.jpg"), view)
        index += 1
    cap.release()
    if not counts:
        print("no frames read", file=sys.stderr)
        return 1
    print(
        f"{Path(args.video).name}: frames {len(counts)}, people/frame avg {np.mean(counts):.1f} max {max(counts)}, "
        f"track ids {len(track_ids)}, ms/frame median {np.median(times_ms):.0f} p95 {np.percentile(times_ms, 95):.0f}, "
        f"tracks with usable face {len(face_tracks)}"
    )
    print(f"suggested --rate {suggest_rate(float(np.percentile(times_ms, 95)))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
