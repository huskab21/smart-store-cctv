"""Unwrap a ceiling 360° fisheye picture (e.g. UniFi AI 360) into two upright panorama strips.

From straight above, people are round heads and shoulders: the person detector and the pose model
were trained on side views and see little. Along the outer ring of the circle the lens sees people
from the side, so we cut that ring open (polar unwrap) and lay it out as two strips stacked:

    top strip    = angles   0..200°   (outer edge at the top, so heads are up)
    bottom strip = angles 180..380°   (20° overlap so nobody is cut in half at the seam)

The circle's centre and radius are found on the first frame (the lens picture is bright, the rest black).
The very centre of the circle (straight down) is dropped: nobody there is seen from the side.
"""

import cv2
import numpy as np

INNER = 0.30  # share of the radius dropped in the middle
OUTER = 0.98  # share of the radius kept (the very edge is blurry and dark)
SPAN_DEG = 200.0  # each strip covers this many degrees: 20° overlap at each seam


def find_circle(frame: np.ndarray) -> tuple[float, float, float]:
    """Centre x, y and radius of the lens circle.

    Players (UniFi web, VLC) show the circle on a black square; the box chosen on screen may also hold
    some white page around it. So: the black square's outline gives the circle; else the bright blob; else the frame.
    """
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    kernel = np.ones((15, 15), np.uint8)
    dark = cv2.morphologyEx((gray < 20).astype(np.uint8), cv2.MORPH_OPEN, kernel)
    ys, xs = np.nonzero(dark)
    if len(xs):
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        if min(bw, bh) > 0.5 * min(w, h) and 0.8 < bw / bh < 1.25:
            return (x0 + x1) / 2, (y0 + y1) / 2, min(bw, bh) / 2
    bright = cv2.morphologyEx((gray > 25).astype(np.uint8), cv2.MORPH_OPEN, kernel)
    contours, _ = cv2.findContours(bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        (x, y), r = cv2.minEnclosingCircle(max(contours, key=cv2.contourArea))
        if 0.3 * min(w, h) < r < 0.55 * max(w, h):
            return float(x), float(y), float(r)
    return w / 2, h / 2, min(w, h) / 2


def build_maps(cx: float, cy: float, radius: float) -> tuple[np.ndarray, np.ndarray]:
    r_in, r_out = INNER * radius, OUTER * radius
    strip_h = max(16, int(r_out - r_in))
    strip_w = max(16, int(np.radians(SPAN_DEG) * (r_in + r_out) / 2))  # keeps people's proportions at mid ring
    u = np.arange(strip_w, dtype=np.float32)
    v = np.arange(strip_h, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)
    r = r_out - vv * (r_out - r_in) / max(strip_h - 1, 1)  # top row = outer edge = heads
    rows_x, rows_y = [], []
    for start_deg in (0.0, 180.0):
        theta = np.radians(start_deg + SPAN_DEG * uu / max(strip_w - 1, 1))
        rows_x.append(cx + r * np.cos(theta))
        rows_y.append(cy + r * np.sin(theta))
    return np.vstack(rows_x).astype(np.float32), np.vstack(rows_y).astype(np.float32)


class FisheyeUnwrap:
    """Wraps a capture (cv2.VideoCapture or ScreenCapture) and returns unwrapped frames."""

    def __init__(self, cap):
        self.cap = cap
        self.maps = None

    def isOpened(self) -> bool:  # noqa: N802
        return self.cap.isOpened()

    def unwrap(self, frame: np.ndarray) -> np.ndarray:
        if self.maps is None:
            self.maps = build_maps(*find_circle(frame))
        return cv2.remap(frame, self.maps[0], self.maps[1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

    def read(self):
        ok, frame = self.cap.read()
        return (True, self.unwrap(frame)) if ok else (False, None)

    def grab(self) -> bool:
        return self.cap.grab()

    def get(self, prop: int) -> float:
        return self.cap.get(prop)

    def release(self) -> None:
        self.cap.release()


def main() -> int:
    """Check: python fisheye.py "<source>" shows what was captured, the circle found, and the unwrap."""
    import sys

    from screen_source import open_source

    if len(sys.argv) != 2:
        print('usage: python fisheye.py "<source, e.g. screen:793,134,944,944>"')
        return 1
    cap = open_source(sys.argv[1])
    ok, frame = cap.read()
    cap.release()
    if not ok:
        print(f"cannot read video from {sys.argv[1]}")
        return 1
    h, w = frame.shape[:2]
    cx, cy, r = find_circle(frame)
    print(f"captured {w}x{h} px, circle centre ({cx:.0f}, {cy:.0f}) radius {r:.0f}")
    if min(w, h) < 500:
        print("!! The captured area is small. Run pick_screen.py again and box the WHOLE circle.")
    if r < 0.4 * min(w, h) or cx - r < -0.05 * w or cx + r > 1.05 * w or cy - r < -0.05 * h or cy + r > 1.05 * h:
        print("!! The circle does not fit the captured area. Run pick_screen.py again and box the WHOLE circle.")
    raw = frame.copy()
    cv2.circle(raw, (int(cx), int(cy)), int(r), (0, 255, 0), 3)
    cv2.circle(raw, (int(cx), int(cy)), int(INNER * r), (0, 255, 255), 2)
    cv2.imwrite("fisheye-check-raw.jpg", raw)
    cv2.imwrite("fisheye-check-unwrap.jpg", cv2.remap(frame, *build_maps(cx, cy, r), cv2.INTER_LINEAR))
    for name in ("fisheye-check-raw.jpg", "fisheye-check-unwrap.jpg"):
        cv2.namedWindow(name, cv2.WINDOW_NORMAL)
        cv2.imshow(name, cv2.imread(name))
    print("Green ring must sit on the edge of the picture circle. Press any key to close.")
    cv2.waitKey(0)
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
