"""Paint the shelves on one camera frame and save them for detect.py --zone.

Hold the left button and paint over the shelves like a brush; the right button rubs out.
Mouse wheel or [ ] changes the brush size, R starts again, Enter saves, Esc quits.
Only the painted parts count, so the aisle between two shelves stays out of the zone.
"""

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from screen_source import open_source


def to_zone(points: list[tuple[int, int]], width: int, height: int) -> list[dict]:
    """Pixel corners -> the normalised [{"x","y"}] form parse_zone() reads."""
    # Clamped: a corner past the picture's edge would be outside 0..1, which detect.py refuses.
    return [{"x": round(min(max(x / width, 0), 1), 4), "y": round(min(max(y / height, 0), 1), 4)} for x, y in points]


MIN_PART = 0.002  # of the picture: a smaller dab is a slip of the hand, and shelf_change.py would watch it as a shelf


def outlines(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    """Painted mask (uint8, 0 = not painted) -> the outline of each painted part as pixel corners, biggest first.
    Outer edges only: a gap closed in on every side is part of the shelf (main() shows it filled)."""
    found, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found = [c for c in found if cv2.contourArea(c) >= MIN_PART * mask.size]
    rings = [cv2.approxPolyDP(c, 1.5, True) for c in sorted(found, key=cv2.contourArea, reverse=True)]
    return [[(int(x), int(y)) for x, y in r.reshape(-1, 2)] for r in rings if len(r) >= 3]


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

    height, width = frame.shape[:2]
    mask = np.zeros((height, width), np.uint8)
    brush = {"r": max(6, width // 40), "last": None, "at": None, "paint": 0}

    def on_mouse(event: int, x: int, y: int, flags: int, _param: object) -> None:
        brush["at"] = (x, y)
        if event in (cv2.EVENT_LBUTTONDOWN, cv2.EVENT_RBUTTONDOWN):
            brush["paint"], brush["last"] = (255 if event == cv2.EVENT_LBUTTONDOWN else 0), (x, y)
        elif event in (cv2.EVENT_LBUTTONUP, cv2.EVENT_RBUTTONUP):
            brush["last"] = None
        elif event == cv2.EVENT_MOUSEWHEEL:
            brush["r"] = min(max(brush["r"] + (2 if cv2.getMouseWheelDelta(flags) > 0 else -2), 2), width // 4)
        if brush["last"]:  # a line from the last point: a fast stroke leaves no gaps
            cv2.line(mask, brush["last"], (x, y), brush["paint"], 2 * brush["r"])
            cv2.circle(mask, (x, y), brush["r"], brush["paint"], -1)
            brush["last"] = (x, y)

    title = "zone: paint the shelves, Enter = save, R = restart, Esc = quit"
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)  # resizable, so a 1080p frame fits a laptop screen
    cv2.resizeWindow(title, 960, round(960 * height / width))  # a DVR sub stream is too small to paint on at 1:1
    cv2.setMouseCallback(title, on_mouse)
    scale = max(width / 1280, 0.5)
    red = np.zeros_like(frame)
    red[:] = (0, 0, 255)
    yellow = np.zeros_like(frame)
    yellow[:] = (0, 255, 255)
    while True:
        # Red = what Enter saves (closed-in gaps filled, dabs too small to be a shelf left out); yellow = paint not saved.
        saved = np.zeros_like(mask)
        for ring in outlines(mask):
            cv2.fillPoly(saved, [np.array(ring, np.int32)], 255)
        view = np.where(mask[:, :, None] > 0, cv2.addWeighted(frame, 0.6, yellow, 0.4, 0), frame)
        view = np.where(saved[:, :, None] > 0, cv2.addWeighted(frame, 0.6, red, 0.4, 0), view)
        if brush["at"]:
            cv2.circle(view, brush["at"], brush["r"], (0, 255, 255), 1)
        cv2.putText(view, "left = paint | right = erase | wheel [ ] = size | R = restart | Enter = save",
                    (10, int(30 * scale)), cv2.FONT_HERSHEY_SIMPLEX, 0.7 * scale, (0, 255, 255), max(1, int(2 * scale)))
        cv2.imshow(title, view)
        key = cv2.waitKey(30) & 0xFF
        if key == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:  # Esc or window closed
            return 1
        if key in (ord("r"), ord("R")):
            mask[:] = 0
        if key in (ord("["), ord("]")):
            brush["r"] = min(max(brush["r"] + (2 if key == ord("]") else -2), 2), width // 4)
        if key in (10, 13) and outlines(mask):
            break
    cv2.destroyAllWindows()
    rings = outlines(mask)
    args.out.write_text(json.dumps([to_zone(ring, width, height) for ring in rings]), encoding="utf-8")
    print(f"saved {len(rings)} painted part(s) to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
