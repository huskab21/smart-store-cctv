"""Smallest vision prototype: person detection + ByteTrack + a shelf PolygonZone.

Sized for one small shop (30-100 m2, 5-10 people). Reads an RTSP stream or a video
file and prints one JSON line each time a tracked person enters or leaves the shelf zone.
"""

import argparse
import json
import sys

import cv2
import numpy as np
import supervision as sv
from ultralytics import YOLO

PERSON_CLASS = 0  # COCO class id for "person"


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
    ap.add_argument("--zone", required=True, help='shelf outline, e.g. \'[{"x":0.2,"y":0.3},...]\'')
    ap.add_argument("--model", default="yolo11n.pt", help="YOLO weights (downloaded on first run)")
    ap.add_argument("--conf", type=float, default=0.4, help="min person confidence")
    # Defaults sized for a shop's cash-register PC (weak CPU, no GPU).
    ap.add_argument("--rate", type=float, default=5, help="frames analysed per second; the rest are skipped")
    ap.add_argument("--imgsz", type=int, default=640, help="model input size in px; 416 is faster but misses small people")
    ap.add_argument("--show", action="store_true", help="open a window with boxes and the zone")
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.source)
    ok, frame = cap.read()
    if not ok:
        print(f"cannot read video from {args.source}", file=sys.stderr)
        return 1
    try:
        polygon = parse_zone(args.zone, frame.shape[1], frame.shape[0])
    except (ValueError, KeyError, TypeError) as err:
        print(f"bad --zone: {err}", file=sys.stderr)
        return 1

    # shortcut: frame index / fps is the clock (RTSP with no fps falls back to 25); use wall time for live alerts.
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    model = YOLO(args.model)
    step = max(1, round(fps / args.rate))  # analyse every step-th source frame
    tracker = sv.ByteTrack(frame_rate=max(1, round(fps / step)))
    # Centre, not feet: the camera looks down at the shelf, so feet rarely fall inside its outline.
    zone = sv.PolygonZone(polygon, triggering_anchors=(sv.Position.CENTER,))
    box_annotator, label_annotator = sv.BoxAnnotator(), sv.LabelAnnotator()
    leave_after = round(fps * 0.5)  # out of the zone this many frames => "leave"; stops flicker on the border
    last_inside: dict = {}  # track id -> last frame index it was inside
    index = 0

    # shortcut: no RTSP reconnect, the loop ends when the stream drops; add a retry before running unattended.
    while ok:
        result = model(frame, classes=[PERSON_CLASS], conf=args.conf, imgsz=args.imgsz, verbose=False)[0]
        detections = tracker.update_with_detections(sv.Detections.from_ultralytics(result))
        in_zone = zone.trigger(detections)
        t = round(index / fps, 2)
        for track in sorted(int(t_id) for t_id, hit in zip(detections.tracker_id, in_zone) if hit):
            if track not in last_inside:
                print(json.dumps({"t": t, "track": track, "event": "enter"}), flush=True)
            last_inside[track] = index
        for track in [k for k, seen in last_inside.items() if index - seen > leave_after]:
            print(json.dumps({"t": t, "track": track, "event": "leave"}), flush=True)
            del last_inside[track]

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
