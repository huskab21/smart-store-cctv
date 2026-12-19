"""Draw the shelf zone on one camera frame and save it for detect.py --zone.

Drag a box for a rectangle, or click corners (any order) for another shape.
Right click removes the last corner, R starts again, Enter saves, Esc quits.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

from screen_source import open_source


def to_zone(points: list[tuple[int, int]], width: int, height: int) -> list[dict]:
    """Pixel corners -> the normalised [{"x","y"}] form parse_zone() reads."""
    # Clamped: a box dragged past the picture's edge gave corners outside 0..1, which detect.py refuses.
    return [{"x": round(min(max(x / width, 0), 1), 4), "y": round(min(max(y / height, 0), 1), 4)} for x, y in points]


def ordered(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Corners sorted around their centre, so clicks in any order give one clean shape, never crossed triangles."""
    if len(points) < 3:
        return list(points)
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    return sorted(points, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="rtsp://... URL, a video file path or screen:... (same as for detect.py)")
    ap.add_argument("out", type=Path, help="where to save, e.g. zone.json")
    ap.add_argument("--fisheye", action="store_true", help="same as detect.py --fisheye (use both or neither)")
    args = ap.parse_args()

    cap = open_source(args.source, args.fisheye)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        print(f"cannot read video from {args.source}", file=sys.stderr)
        return 1

    points: list[tuple[int, int]] = []
    drag: dict = {"start": None, "now": None}

    def on_mouse(event: int, x: int, y: int, _flags: int, _param: object) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            drag["start"] = drag["now"] = (x, y)
        elif event == cv2.EVENT_MOUSEMOVE and drag["start"]:
            drag["now"] = (x, y)
        elif event == cv2.EVENT_LBUTTONUP and drag["start"]:
            (x0, y0), drag["start"] = drag["start"], None
            if abs(x - x0) > 10 and abs(y - y0) > 10:  # dragged: a rectangle replaces everything
                points[:] = [(x0, y0), (x, y0), (x, y), (x0, y)]
            else:  # clicked: one more corner
                points.append((x, y))
        elif event == cv2.EVENT_RBUTTONDOWN and points:
            points.pop()

    title = "zone: drag a box (or click corners), Enter = save, R = restart, Esc = quit"
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)  # resizable, so a 1080p frame fits a laptop screen
    cv2.setMouseCallback(title, on_mouse)
    scale = max(frame.shape[1] / 1280, 1.0)
    while True:
        view = frame.copy()
        shape = ordered(points)
        if drag["start"] and drag["now"]:
            cv2.rectangle(view, drag["start"], drag["now"], (0, 255, 255), max(1, int(2 * scale)))
        if len(shape) >= 3:
            fill = view.copy()
            cv2.fillPoly(fill, [np.array(shape, dtype=np.int32)], (0, 0, 255))
            view = cv2.addWeighted(fill, 0.25, view, 0.75, 0)
        if len(shape) > 1:
            cv2.polylines(view, [np.array(shape, dtype=np.int32)], len(shape) > 2, (0, 0, 255), max(1, int(2 * scale)))
        for p in points:
            cv2.circle(view, p, max(4, int(6 * scale)), (0, 0, 255), -1)
        cv2.putText(view, "drag = box | click = corner | right click = undo | R = restart | Enter = save",
                    (10, int(30 * scale)), cv2.FONT_HERSHEY_SIMPLEX, 0.7 * scale, (0, 255, 255), max(1, int(2 * scale)))
        cv2.imshow(title, view)
        key = cv2.waitKey(30) & 0xFF
        if key == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:  # Esc or window closed
            return 1
        if key in (ord("r"), ord("R")):
            points.clear()
        if key in (10, 13) and len(points) >= 3:
            break
    cv2.destroyAllWindows()
    shape = ordered(points)
    args.out.write_text(json.dumps(to_zone(shape, frame.shape[1], frame.shape[0])), encoding="utf-8")
    print(f"saved {len(shape)} corners to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
