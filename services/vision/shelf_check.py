"""Empty-shelf check: the same maths as landing/shelf/shelf-diff.js, so the browser page and the shop PC agree.

Each shelf zone of a new snapshot is compared with a reference snapshot of the full shelf: edge density per
column strip (products have outlines and labels, an empty back panel has few) gives a fill level 0..1.
Both sides are checked against landing/shelf/shelf-fixture.json (test_shelf.py and shelf-diff.test.js).
"""

import math

import cv2
import numpy as np

GRAB_WIDTH, GRAB_HEIGHT = 320, 240  # view.js: the browser compares 320x240 grayscale copies too
DEFAULTS = {
    "pixelDelta": 30,
    "edgeThreshold": 40,
    "changedRatio": 0.25,
    "strips": 8,
    "lowFill": 0.3,
    "emptyFill": 0.1,
    "minEdgeDensity": 0.02,
    "maxLight": 2,
}
LOW = ("low", "maybe_empty")


def crop_43(frame: np.ndarray) -> np.ndarray:
    """The centre 4:3 part of the picture, the part the browser page shows and the zones are drawn on (view.js)."""
    h, w = frame.shape[:2]
    target = GRAB_WIDTH / GRAB_HEIGHT
    sw, sh = (h * target, h) if w / h > target else (w, w / target)
    x0, y0 = int((w - sw) / 2), int((h - sh) / 2)
    return frame[y0 : y0 + int(sh), x0 : x0 + int(sw)]


def grab_gray(frame: np.ndarray) -> np.ndarray:
    """BGR camera frame -> 320x240 grayscale of its centre 4:3 part, like view.js grabGray."""
    crop = crop_43(frame)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    return cv2.resize(gray, (GRAB_WIDTH, GRAB_HEIGHT), interpolation=cv2.INTER_AREA)


def _round(v: float) -> int:
    return math.floor(v + 0.5)  # JS Math.round; Python's round() rounds halves to even


def bounds(g: np.ndarray, r: dict) -> tuple[int, int, int, int] | None:
    """Normalised rect -> pixel (x0, x1, y0, y1), clamped; None when the zone has no pixels."""
    h, w = g.shape
    x0 = max(0, math.floor(min(r["x1"], r["x2"]) * w))
    x1 = min(w, math.ceil(max(r["x1"], r["x2"]) * w))
    y0 = max(0, math.floor(min(r["y1"], r["y2"]) * h))
    y1 = min(h, math.ceil(max(r["y1"], r["y2"]) * h))
    return (x0, x1, y0, y1) if x1 - x0 >= 2 and y1 - y0 >= 2 else None


def _mean(g: np.ndarray, b: tuple[int, int, int, int]) -> float:
    x0, x1, y0, y1 = b
    return float(g[y0:y1, x0:x1].mean())


def _edges(g: np.ndarray, b: tuple[int, int, int, int], cfg: dict, light: float = 1.0) -> float:
    x0, x1, y0, y1 = b
    z = g[y0:y1, x0:x1].astype(np.int16)
    grad = np.abs(z[:-1, 1:] - z[:-1, :-1]) + np.abs(z[1:, :-1] - z[:-1, :-1])
    return int((grad > cfg["edgeThreshold"] * light).sum()) / max(1, (x1 - x0 - 1) * (y1 - y0 - 1))


def changed_share(ref: np.ndarray, cur: np.ndarray, rect: dict, cfg: dict = DEFAULTS) -> float:
    b = bounds(ref, rect)
    if not b:
        return 0.0
    x0, x1, y0, y1 = b
    shift = _mean(cur, b) - _mean(ref, b)
    diff = cur[y0:y1, x0:x1].astype(np.float64) - ref[y0:y1, x0:x1] - shift
    return float((np.abs(diff) > cfg["pixelDelta"]).mean())


def light_ratio(ref: np.ndarray, cur: np.ndarray, rect: dict, cfg: dict = DEFAULTS) -> float:
    b = bounds(ref, rect)
    if not b:
        return 1.0
    r = _mean(cur, b) / max(1.0, _mean(ref, b))
    return min(cfg["maxLight"], max(1 / cfg["maxLight"], r))


def fill_share(ref: np.ndarray, cur: np.ndarray, rect: dict, cfg: dict = DEFAULTS, light: float | None = None) -> float:
    b = bounds(ref, rect)
    if not b:
        return 0.0
    light = light_ratio(ref, cur, rect, cfg) if light is None else light
    x0, x1, y0, y1 = b
    width = (x1 - x0) / cfg["strips"]
    ratios = []
    for k in range(cfg["strips"]):
        strip = (_round(x0 + k * width), _round(x0 + (k + 1) * width), y0, y1)
        if strip[1] - strip[0] < 2:
            continue
        ref_edges = _edges(ref, strip, cfg)
        if ref_edges >= cfg["minEdgeDensity"]:
            ratios.append(min(1.0, _edges(cur, strip, cfg, light) / ref_edges))
    return sum(ratios) / len(ratios) if ratios else 0.0


def check_zone(ref: np.ndarray, cur: np.ndarray, rect: dict, cfg: dict = DEFAULTS) -> dict:
    """{status, changed, refEdges, curEdges, fill}; status ok / changed / low / maybe_empty / unknown."""
    unknown = {"status": "unknown", "changed": 0, "refEdges": 0, "curEdges": 0, "fill": 0}
    b = bounds(ref, rect)
    if ref.shape != cur.shape or not b:
        return unknown
    ref_edges = _edges(ref, b, cfg)
    if ref_edges < cfg["minEdgeDensity"]:
        return {**unknown, "refEdges": ref_edges}
    light = light_ratio(ref, cur, rect, cfg)
    cur_edges = _edges(cur, b, cfg, light)
    changed = changed_share(ref, cur, rect, cfg)
    fill = fill_share(ref, cur, rect, cfg, light)
    status = "ok"
    if fill <= cfg["emptyFill"]:
        status = "maybe_empty"
    elif fill < cfg["lowFill"]:
        status = "low"
    elif changed >= cfg["changedRatio"]:
        status = "changed"
    return {"status": status, "changed": changed, "refEdges": ref_edges, "curEdges": cur_edges, "fill": fill}
