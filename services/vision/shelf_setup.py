"""Shelf setup page on this PC: shows the camera picture, the owner drags a box round each shelf and types the
shelf and product, picks how often to check, «Хадгалах» writes shelves.json and that same picture as reference.png (the full shelf) for shelf.py.

    python shelf_setup.py rtsp://admin:PASS@192.168.1.64:554/Streaming/Channels/101   # opens http://127.0.0.1:8765
    python shelf_setup.py 0                                                            # this PC's webcam

Listens on 127.0.0.1 only: the page can save files, so nobody else on the shop network may reach it.
"""

import argparse
import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

from shelf import DEFAULT_EVERY_MIN, EVERY_CHOICES, MAX_POINTS, load_every, load_shelves, outline_of, snapshot
from shelf_check import check_zone, crop_43, grab_gray
from screen_source import is_live, open_source

PAGE = Path(__file__).with_name("shelf_setup.html")
MAX_BODY = 1_000_000  # 50 hand-drawn shelves of 400 points each
MAX_SHELVES = 50
MAX_NAME = 80
IDLE_S = 15  # the page asked for no picture this long: the DVR stream is closed again


def parse_setup(body: bytes) -> dict:
    """The page's POST body -> clean shelves.json content; ValueError (Mongolian, shown to the owner) when anything is off."""
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        raise ValueError("Буруу өгөгдөл ирлээ.") from None
    items = data.get("shelves") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("Дор хаяж нэг тавиур зурна уу.")
    if len(items) > MAX_SHELVES:
        raise ValueError(f"{MAX_SHELVES}-аас олон тавиур зурах боломжгүй.")
    shelves = []
    for i, item in enumerate(items, 1):
        name = item.get("name") if isinstance(item, dict) else None
        rect = item.get("rect") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME:
            raise ValueError(f"{i}-р тавиурт нэр бичнэ үү ({MAX_NAME} тэмдэгтээс богино).")
        outline = outline_of(item) if "outline" in item else None
        if "outline" in item:
            if not outline or not all(0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 for p in outline):
                raise ValueError(f"{i}-р тавиурын зураас буруу байна ({MAX_POINTS} хүртэл цэг). Дахин зурна уу.")
            outline = [{"x": p["x"], "y": p["y"]} for p in outline]
            xs, ys = [p["x"] for p in outline], [p["y"] for p in outline]
            rect = {"x1": min(xs), "y1": min(ys), "x2": max(xs), "y2": max(ys)}  # the box always follows the outline
        coords = [rect.get(k) if isinstance(rect, dict) else None for k in ("x1", "y1", "x2", "y2")]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in coords):
            raise ValueError(f"{i}-р тавиурын хүрээ буруу байна.")
        x1, y1, x2, y2 = coords
        if x2 - x1 < 0.01 or y2 - y1 < 0.01:
            raise ValueError(f"{i}-р тавиур хэт жижиг байна. Дахин зурна уу.")
        shelf = {"name": name.strip(), "rect": {"x1": x1, "y1": y1, "x2": x2, "y2": y2}}
        shelves.append({**shelf, "outline": outline} if outline else shelf)
    every = data.get("every_min", DEFAULT_EVERY_MIN)
    if every not in EVERY_CHOICES or isinstance(every, bool):
        raise ValueError("Шалгах давтамжийг жагсаалтаас сонгоно уу.")
    return {"shelves": shelves, "every_min": every}


def check_all(ref_img: np.ndarray, frame: np.ndarray, shelves: list[dict]) -> list[dict]:
    ref, cur = grab_gray(ref_img), grab_gray(frame)
    return [{"name": s["name"], **check_zone(ref, cur, s["rect"], outline=outline_of(s))} for s in shelves]


def make_handler(source: str, shelves_path: Path) -> type[BaseHTTPRequestHandler]:
    reference = shelves_path.with_name("reference.png")
    shown: dict[str, np.ndarray] = {}  # the last picture the page showed: saved as the reference, so they match
    lock = threading.Lock()
    live: dict = {}  # "cap": the DVR stream kept open for the page, "timer": closes it after IDLE_S
    live_lock = threading.Lock()

    def close_live() -> None:
        with live_lock:
            cap = live.pop("cap", None)
        if cap is not None:
            cap.release()

    def fresh() -> np.ndarray | None:
        """A fresh frame. A DVR stream stays open between the page's pictures: opening one takes seconds (2.8 s on a
        Dahua DVR), reading an open one does not. A webcam is opened each time as before (snapshot())."""
        if not is_live(source):
            return snapshot(source)
        with live_lock:
            cap = live.get("cap")
            if cap is None or not cap.isOpened():  # first picture, closed when idle, or the stream dropped
                if cap is not None:
                    cap.release()
                cap = live["cap"] = open_source(source)
            ok, frame = cap.read()
            if "timer" in live:
                live["timer"].cancel()
            live["timer"] = threading.Timer(IDLE_S, close_live)
            live["timer"].daemon = True
            live["timer"].start()
        return frame if ok else None

    class Handler(BaseHTTPRequestHandler):
        def send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, code: int, data: object) -> None:
            self.send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def do_GET(self) -> None:
            path = self.path.split("?")[0]
            if path == "/":
                self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif path == "/frame.jpg":
                frame = fresh()
                if frame is None:
                    self.send_json(502, {"error": "Камераас зураг ирсэнгүй. Хаяг болон DVR асаалттай эсэхийг шалгана уу."})
                    return
                with lock:
                    shown["frame"] = frame
                ok, jpg = cv2.imencode(".jpg", crop_43(frame), [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ok:
                    self.send_json(500, {"error": "Зураг хөрвүүлж чадсангүй."})
                    return
                self.send(200, jpg.tobytes(), "image/jpeg")
            elif path == "/shelves":
                saved = shelves_path.exists()
                self.send_json(200, {"shelves": load_shelves(shelves_path) if saved else [],
                                     "every_min": int(load_every(shelves_path) // 60) if saved else DEFAULT_EVERY_MIN,
                                     "choices": EVERY_CHOICES})
            elif path == "/check":
                self.check()
            else:
                self.send_json(404, {"error": "Олдсонгүй."})

        def check(self) -> None:
            ref_img = cv2.imread(str(reference)) if reference.exists() else None
            shelves = load_shelves(shelves_path) if shelves_path.exists() else []
            if ref_img is None or not shelves:
                self.send_json(409, {"error": "Эхлээд тавиураа зураад «Хадгалах» дарна уу."})
                return
            frame = fresh()
            if frame is None:
                self.send_json(502, {"error": "Камераас зураг ирсэнгүй."})
                return
            self.send_json(200, {"results": check_all(ref_img, frame, shelves)})

        def do_POST(self) -> None:
            if self.path != "/save":
                self.send_json(404, {"error": "Олдсонгүй."})
                return
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 < size <= MAX_BODY:
                self.send_json(413, {"error": "Өгөгдөл хэт том байна."})
                return
            try:
                setup = parse_setup(self.rfile.read(size))
            except ValueError as err:
                self.send_json(400, {"error": str(err)})
                return
            with lock:
                frame = shown.get("frame")
            if frame is None:
                self.send_json(409, {"error": "Эхлээд камерын зураг харагдах ёстой."})
                return
            if not cv2.imwrite(str(reference), frame):
                self.send_json(500, {"error": "Зураг хадгалж чадсангүй. Хавтасны эрхийг шалгана уу."})
                return
            shelves_path.write_text(json.dumps(setup, ensure_ascii=False, indent=2), encoding="utf-8")
            self.send_json(200, {"saved": len(setup["shelves"])})

        def log_message(self, *_: object) -> None:
            pass  # the owner sees the page, not a request log

    return Handler


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Mongolian text; a Windows console or log file is cp1252 otherwise
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="rtsp://... of the DVR channel, or 0 for this PC's webcam")
    ap.add_argument("--shelves", type=Path, default=Path("shelves.json"))
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.source, args.shelves))
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Тавиурын тохиргоо: {url}  (хаахдаа Ctrl+C)", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
