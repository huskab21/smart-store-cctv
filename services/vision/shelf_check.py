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


Box = tuple[int, int, int, int, np.ndarray]  # x0, x1, y0, y1 and the mask (True = inside) of those pixels


def in_outline(outline: list[dict], xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Even-odd ray cast, the formula of rules.js inPolygon, so both sides pick the same pixels."""
    inside = np.zeros(np.broadcast(xs, ys).shape, bool)
    with np.errstate(divide="ignore", invalid="ignore"):  # flat edges divide by 0 but never cross a row
        for a, b in zip(outline, outline[-1:] + outline[:-1]):
            cross = (a["y"] > ys) != (b["y"] > ys)
            inside ^= cross & (xs < (b["x"] - a["x"]) * (ys - a["y"]) / (b["y"] - a["y"]) + a["x"])
    return inside


def bounds(g: np.ndarray, r: dict, outline: list[dict] | None = None) -> Box | None:
    """Normalised rect (and outline) -> pixel box, clamped; None when the zone has no pixels.
    A pixel is in the outline when its centre is."""
    h, w = g.shape
    x0 = max(0, math.floor(min(r["x1"], r["x2"]) * w))
    x1 = min(w, math.ceil(max(r["x1"], r["x2"]) * w))
    y0 = max(0, math.floor(min(r["y1"], r["y2"]) * h))
    y1 = min(h, math.ceil(max(r["y1"], r["y2"]) * h))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    if not outline:
        return x0, x1, y0, y1, np.ones((y1 - y0, x1 - x0), bool)
    xs = (np.arange(x0, x1) + 0.5) / w
    ys = (np.arange(y0, y1)[:, None] + 0.5) / h
    mask = in_outline(outline, xs[None, :], ys)
    return (x0, x1, y0, y1, mask) if mask.any() else None


def _mean(g: np.ndarray, b: Box) -> float:
    x0, x1, y0, y1, mask = b
    return float(g[y0:y1, x0:x1][mask].sum()) / max(1, int(mask.sum()))


def _edges(g: np.ndarray, b: Box, cfg: dict, light: float = 1.0) -> float:
    x0, x1, y0, y1, mask = b
    z = g[y0:y1, x0:x1].astype(np.int16)
    grad = np.abs(z[:-1, 1:] - z[:-1, :-1]) + np.abs(z[1:, :-1] - z[:-1, :-1])
    m = mask[:-1, :-1]
    return int((grad > cfg["edgeThreshold"] * light)[m].sum()) / max(1, int(m.sum()))


def _changed(ref: np.ndarray, cur: np.ndarray, b: Box, cfg: dict) -> float:
    x0, x1, y0, y1, mask = b
    shift = _mean(cur, b) - _mean(ref, b)
    diff = cur[y0:y1, x0:x1].astype(np.float64) - ref[y0:y1, x0:x1] - shift
    return float((np.abs(diff[mask]) > cfg["pixelDelta"]).mean())


def _light(ref: np.ndarray, cur: np.ndarray, b: Box, cfg: dict) -> float:
    r = _mean(cur, b) / max(1.0, _mean(ref, b))
    return min(cfg["maxLight"], max(1 / cfg["maxLight"], r))


def _fill(ref: np.ndarray, cur: np.ndarray, b: Box, cfg: dict, light: float) -> float:
    x0, x1, y0, y1, mask = b
    width = (x1 - x0) / cfg["strips"]
    ratios = []
    for k in range(cfg["strips"]):
        sx0, sx1 = _round(x0 + k * width), _round(x0 + (k + 1) * width)
        if sx1 - sx0 < 2:
            continue
        strip = (sx0, sx1, y0, y1, mask[:, sx0 - x0 : sx1 - x0])
        ref_edges = _edges(ref, strip, cfg)
        if ref_edges >= cfg["minEdgeDensity"]:
            ratios.append(min(1.0, _edges(cur, strip, cfg, light) / ref_edges))
    return sum(ratios) / len(ratios) if ratios else 0.0


def changed_share(ref: np.ndarray, cur: np.ndarray, rect: dict, cfg: dict = DEFAULTS, outline: list[dict] | None = None) -> float:
    b = bounds(ref, rect, outline)
    return _changed(ref, cur, b, cfg) if b else 0.0


def light_ratio(ref: np.ndarray, cur: np.ndarray, rect: dict, cfg: dict = DEFAULTS, outline: list[dict] | None = None) -> float:
    b = bounds(ref, rect, outline)
    return _light(ref, cur, b, cfg) if b else 1.0


def fill_share(ref: np.ndarray, cur: np.ndarray, rect: dict, cfg: dict = DEFAULTS, light: float | None = None,
               outline: list[dict] | None = None) -> float:
    b = bounds(ref, rect, outline)
    if not b:
        return 0.0
    return _fill(ref, cur, b, cfg, _light(ref, cur, b, cfg) if light is None else light)


def check_zone(ref: np.ndarray, cur: np.ndarray, rect: dict, cfg: dict = DEFAULTS, outline: list[dict] | None = None) -> dict:
    """{status, changed, refEdges, curEdges, fill}; status ok / changed / low / maybe_empty / unknown.
    With an outline (a hand-drawn shelf) only the pixels inside it count; rect is then its bounding box."""
    unknown = {"status": "unknown", "changed": 0, "refEdges": 0, "curEdges": 0, "fill": 0}
    b = bounds(ref, rect, outline) if ref.shape == cur.shape else None
    if not b:
        return unknown
    ref_edges = _edges(ref, b, cfg)
    if ref_edges < cfg["minEdgeDensity"]:
        return {**unknown, "refEdges": ref_edges}
    light = _light(ref, cur, b, cfg)
    cur_edges = _edges(cur, b, cfg, light)
    changed = _changed(ref, cur, b, cfg)
    fill = _fill(ref, cur, b, cfg, light)
    status = "ok"
    if fill <= cfg["emptyFill"]:
        status = "maybe_empty"
    elif fill < cfg["lowFill"]:
        status = "low"
    elif changed >= cfg["changedRatio"]:
        status = "changed"
    return {"status": status, "changed": changed, "refEdges": ref_edges, "curEdges": cur_edges, "fill": fill}
