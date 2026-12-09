"""Draw the shelf zone on one camera frame and save it for detect.py --zone.

Left click adds a corner, right click removes the last one, Enter saves, Esc quits.
"""

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np


def to_zone(points: list[tuple[int, int]], width: int, height: int) -> list[dict]:
    """Pixel corners -> the normalised [{"x","y"}] form parse_zone() reads."""
    return [{"x": round(x / width, 4), "y": round(y / height, 4)} for x, y in points]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="rtsp://... URL or a video file path (same as for detect.py)")
    ap.add_argument("out", type=Path, help="where to save, e.g. zone.json")
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.source)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        print(f"cannot read video from {args.source}", file=sys.stderr)
        return 1

    points: list[tuple[int, int]] = []

    def on_mouse(event: int, x: int, y: int, _flags: int, _param: object) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            points.append((x, y))
        elif event == cv2.EVENT_RBUTTONDOWN and points:
            points.pop()

    title = "zone: click corners, Enter = save, Esc = quit"
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)  # resizable, so a 1080p frame fits a laptop screen
    cv2.setMouseCallback(title, on_mouse)
    while True:
        view = frame.copy()
        for p in points:
            cv2.circle(view, p, 5, (0, 0, 255), -1)
        if len(points) > 1:
            cv2.polylines(view, [np.array(points, dtype=np.int32)], len(points) > 2, (0, 0, 255), 2)
        cv2.imshow(title, view)
        key = cv2.waitKey(30) & 0xFF
        if key == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:  # Esc or window closed
            return 1
        if key in (10, 13) and len(points) >= 3:
            break
    cv2.destroyAllWindows()
    args.out.write_text(json.dumps(to_zone(points, frame.shape[1], frame.shape[0])), encoding="utf-8")
    print(f"saved {len(points)} corners to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
