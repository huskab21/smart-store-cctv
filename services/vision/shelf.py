"""Empty-shelf alerts on the shop PC: every few minutes one snapshot from the DVR, each named shelf zone is
compared with a photo of the full shelf, and a running-low shelf goes to Telegram with a picture.

    python shelf.py rtsp://admin:PASS@192.168.1.64:554/Streaming/Channels/101 --save-reference   # shelf full now
    python shelf.py rtsp://admin:PASS@192.168.1.64:554/Streaming/Channels/101                     # watch
    python shelf.py 0 --once                                                                       # webcam, one check

Hikvision: channel N main stream is /Streaming/Channels/N01 (N02 is the small sub-stream). Same for any camera
source detect.py takes (0 = this PC's webcam). shelves.json: {"shelves": [{"name": "2-р тавиур · Кока-Кола 1.5л",
"rect": {"x1": 0.1, "y1": 0.2, "x2": 0.5, "y2": 0.4}, "outline": [{"x": 0.1, "y": 0.2}, ...]}], "every_min": 10},
as shares of the centre 4:3 part of the picture. outline (optional) is the shelf drawn by hand, rect its bounding box;
only the pixels inside the outline are compared. reference.png sits next to it; shelf_setup.py's page draws and saves both. One JSON line per check goes to stdout.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from alerts import notify
from cloud_upload import upload_check
from screen_source import open_source
from shelf_check import LOW, check_zone, crop_43, grab_gray

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")  # DVRs over UDP smear frames
DARK = 35  # mean brightness under this: lights off, shop closed, nothing to judge
READS = 10  # good frames per snapshot: an RTSP stream needs a keyframe, exposure needs a moment to settle
WARMUP_S = 5  # a laptop webcam gives near-black frames for ~3 s after it opens; a shop that is dark gives up here
MAX_READS = 300  # a dead stream fails each read at once: stop spinning
EVERY_CHOICES = (10, 20, 30, 60, 180, 360)  # minutes the setup page offers
DEFAULT_EVERY_MIN = 10
MAX_POINTS = 400  # a hand-drawn outline keeps at most this many points (the setup page thins it)
STATUS_TEXT = {"low": "дуусч байна", "maybe_empty": "хоосон байж магадгүй"}


def snapshot(source: str) -> np.ndarray | None:
    """One fresh frame. The stream is opened and closed each time, so no old buffered frame is ever read.
    Reads until READS frames came out not dark (or WARMUP_S passed), so a webcam's black start is skipped."""
    cap = open_source(source)
    frame = None
    lit = 0
    deadline = time.monotonic() + WARMUP_S
    try:
        for _ in range(MAX_READS):
            ok, img = cap.read()
            if ok and img is not None:
                frame = img
                lit += int(img.mean() >= DARK)
            if lit >= READS or time.monotonic() > deadline:
                break
    finally:
        cap.release()
    return frame


def load_shelves(path: Path) -> list[dict]:
    """The named zones; a malformed entry is skipped, not fatal (the owner may have edited the file by hand)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    keys = ("x1", "y1", "x2", "y2")
    return [s for s in data.get("shelves", []) if isinstance(s.get("name"), str)
            and all(isinstance(s.get("rect", {}).get(k), (int, float)) for k in keys)]


def is_num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def outline_of(shelf: dict) -> list[dict] | None:
    """The hand-drawn outline, or None when the shelf has none (a box) or it is malformed."""
    pts = shelf.get("outline")
    if not isinstance(pts, list) or not 3 <= len(pts) <= MAX_POINTS:
        return None
    return pts if all(isinstance(p, dict) and is_num(p.get("x")) and is_num(p.get("y")) for p in pts) else None


def corners(shelf: dict) -> list[dict]:
    """The outline to draw: the hand-drawn one, or the box's 4 corners."""
    r = shelf["rect"]
    return outline_of(shelf) or [{"x": r["x1"], "y": r["y1"]}, {"x": r["x2"], "y": r["y1"]},
                                 {"x": r["x2"], "y": r["y2"]}, {"x": r["x1"], "y": r["y2"]}]


def load_every(path: Path) -> float:
    """Seconds between checks the owner picked on the setup page («every_min»), 10 min when missing or odd."""
    every = json.loads(path.read_text(encoding="utf-8")).get("every_min")
    return every * 60 if every in EVERY_CHOICES else DEFAULT_EVERY_MIN * 60


def stamps(*files: Path) -> list[float]:
    """When each file last changed (0 while missing, e.g. mid-save)."""
    return [f.stat().st_mtime if f.exists() else 0.0 for f in files]


def low_now(ref: np.ndarray, gray: np.ndarray, shelves: list[dict]) -> dict[int, dict]:
    """Index -> result for each shelf that reads low or empty."""
    results = {i: check_zone(ref, gray, s["rect"], outline=outline_of(s)) for i, s in enumerate(shelves)}
    return {i: r for i, r in results.items() if r["status"] in LOW}


def to_alert(alerted: set[int], first: dict[int, dict], again: dict[int, dict]) -> tuple[set[int], set[int]]:
    """(shelves to alert now, shelves alerted so far). A shelf alerts once when it reads low twice in a row
    (a person in front reads low once), and may alert again only after it read full (restocked)."""
    new = (set(first) & set(again)) - alerted
    return new, (alerted | new) & set(again)


def photo(frame: np.ndarray, shelves: list[dict], low: set[int]) -> bytes:
    """JPEG of the compared 4:3 part with each low shelf painted red and numbered; full shelves are not marked."""
    view = crop_43(frame).copy()
    h, w = view.shape[:2]
    red = (38, 38, 220)
    paint = view.copy()
    shapes = {i: np.array([[int(p["x"] * w), int(p["y"] * h)] for p in corners(shelves[i])], np.int32) for i in low}
    for pts in shapes.values():
        cv2.fillPoly(paint, [pts], red)
    view = cv2.addWeighted(paint, 0.45, view, 0.55, 0)
    for i, pts in shapes.items():
        cv2.polylines(view, [pts], True, red, 3)
        x, y = pts.min(axis=0)
        cv2.putText(view, str(i + 1), (int(x) + 6, int(y) + 28), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    ok, jpg = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return jpg.tobytes() if ok else b""


def alert_text(shelves: list[dict], results: dict[int, dict], which: set[int]) -> str:
    lines = [f"{i + 1}. {shelves[i]['name']}: {STATUS_TEXT[results[i]['status']]} (~{round(results[i]['fill'] * 100)}% үлдсэн)"
             for i in sorted(which)]
    return "Тавиур шалгаарай:\n" + "\n".join(lines)


def training_pair(frame: np.ndarray, ref: np.ndarray, shelves: list[dict]) -> tuple[bytes, dict]:
    """The whole picture (JPEG, at most 1280 wide) and every shelf's reading, for labelling and training later."""
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (1280, round(h * 1280 / w)), interpolation=cv2.INTER_AREA) if w > 1280 else frame
    ok, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 85])
    gray = grab_gray(frame)
    readings = []
    for s in shelves:
        r = check_zone(ref, gray, s["rect"], outline=outline_of(s))
        readings.append({"name": s["name"], "rect": s["rect"], "outline": outline_of(s),
                         "status": r["status"], "fill": round(float(r["fill"]), 3)})
    meta = {"source": "shelf.py", "crop": "centre 4:3 (shelf coordinates are shares of it)",
            "width": int(small.shape[1]), "height": int(small.shape[0]), "shelves": readings, "label": None}
    return (jpg.tobytes() if ok else b""), meta


def emit(event: dict) -> None:
    print(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), **event}, ensure_ascii=False), flush=True)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Mongolian text; a Windows console or log file is cp1252 otherwise
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="rtsp://... of the DVR channel, or 0 for this PC's webcam")
    ap.add_argument("--shelves", type=Path, default=Path("shelves.json"))
    ap.add_argument("--every", type=float, help="seconds between checks (default: picked on the setup page, else 10 min)")
    ap.add_argument("--recheck", type=float, default=30, help="seconds before a low shelf is checked again")
    ap.add_argument("--once", action="store_true", help="one check, then exit")
    ap.add_argument("--save-reference", action="store_true", help="save the picture now as the full shelf, then exit")
    args = ap.parse_args()
    reference = args.shelves.with_name("reference.png")

    if args.save_reference:
        frame = snapshot(args.source)
        if frame is None:
            print(f"no picture from {args.source}: check the address and that the DVR is on", file=sys.stderr)
            return 1
        cv2.imwrite(str(reference), frame)
        print(f"saved {reference}")
        return 0
    if not args.shelves.exists() or not reference.exists():
        print(f"need {args.shelves} and {reference}: draw the shelves, then run with --save-reference", file=sys.stderr)
        return 1
    shelves = load_shelves(args.shelves)
    every = args.every or load_every(args.shelves)
    ref_img = cv2.imread(str(reference))
    if not shelves or ref_img is None:
        print(f"no shelves in {args.shelves} or unreadable {reference}", file=sys.stderr)
        return 1
    ref = grab_gray(ref_img)
    saved = stamps(args.shelves, reference)

    alerted: set[int] = set()
    while True:
        if stamps(args.shelves, reference) != saved:
            print("shelves re-saved on the setup page: restarting to read them", file=sys.stderr)
            return 0  # windows/shelf-run.bat starts it again in 10 s
        frame = snapshot(args.source)
        if frame is None:
            emit({"event": "no_picture"})  # DVR off or network down: try again next time
        elif grab_gray(frame).mean() < DARK:
            emit({"event": "dark"})
        else:
            first = low_now(ref, grab_gray(frame), shelves)
            again = first
            if set(first) - alerted:
                time.sleep(args.recheck)
                frame = snapshot(args.source)
                again = low_now(ref, grab_gray(frame), shelves) if frame is not None else {}
            new, alerted = to_alert(alerted, first, again)
            emit({"event": "check", "low": {shelves[i]["name"]: round(r["fill"], 2) for i, r in again.items()}})
            if frame is not None:
                upload_check(*training_pair(frame, ref, shelves))  # only when supabase.txt is set up
            if new:
                notify(alert_text(shelves, again, new), photo(frame, shelves, set(again)))
        if args.once:
            return 0
        until = time.time() + every
        while time.time() < until and stamps(args.shelves, reference) == saved:  # a re-save wakes it early
            time.sleep(5)


if __name__ == "__main__":
    sys.exit(main())
