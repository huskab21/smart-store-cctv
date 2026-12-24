"""Owner's web page: suspicious clips from clip_worker.py, newest first, with a "theft / false alarm" button.

The owner's answers go to feedback.csv (clip,verdict,at); they become labels for tuning the rules.
Password: DASHBOARD_PASSWORD in the environment, sent with HTTP Basic auth (any user name).
shortcut: one password for one shop; give each owner a login before a second shop shares the server.
"""

import argparse
import base64
import csv
import hmac
import html
import json
import os
import sys
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from footfall_page import footfall_page, parse_span

PLACE_TEXT = {"pocket": "халаасандаа", "chest": "хувцасныхаа дотор", "bag": "цүнхэндээ"}
VERDICTS = {"theft": "Хулгай", "false": "Буруу дохио"}


def read_alerts(root: Path) -> list[dict]:
    """Alerts whose clip still exists (old ones are pruned by the worker), newest first."""
    path = root / "alerts.jsonl"
    if not path.exists():
        return []
    alerts = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            alert = json.loads(line)
        except json.JSONDecodeError:
            continue
        if (root / "alerts" / Path(alert.get("clip", "")).name).is_file():
            alerts.append(alert)
    return alerts[::-1]


def clip_path(root: Path, name: str) -> Path | None:
    """Only a plain file name inside alerts/: no '..' or folders from the URL."""
    if not name or name != Path(name).name or not name.endswith(".mp4"):
        return None
    path = root / "alerts" / name
    return path if path.is_file() else None


def event_text(event: dict) -> str:
    kind = str(event.get("event", ""))
    if kind == "watchlist":
        return f"Сэжигтэн: {event.get('name', '?')}"
    return f"Бараагаа {PLACE_TEXT.get(kind.split(':')[-1], 'нуусан')} хийсэн"


def page(alerts: list[dict]) -> str:
    rows = []
    for alert in alerts:
        clip = html.escape(alert["clip"], quote=True)
        lines = "".join(f"<li>{html.escape(str(e.get('at', '')))} — {html.escape(event_text(e))}</li>" for e in alert.get("events", []))
        buttons = "".join(
            f'<button name="verdict" value="{key}">{label}</button>' for key, label in VERDICTS.items()
        )
        rows.append(
            f'<article><h2>{html.escape(str(alert.get("camera", "")))}</h2><ul>{lines}</ul>'
            f'<video controls preload="metadata" src="/clips/{clip}"></video>'
            f'<form method="post" action="/feedback"><input type="hidden" name="clip" value="{clip}">{buttons}</form></article>'
        )
    body = "".join(rows) or "<p>Сэжигтэй үйлдэл бүртгэгдээгүй байна.</p>"
    return f"""<!DOCTYPE html><html lang="mn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Сэжигтэй үйлдлүүд</title>
<style>body{{font-family:system-ui,sans-serif;max-width:720px;margin:0 auto;padding:16px}}
article{{border:1px solid #ddd;border-radius:8px;padding:12px;margin:12px 0}}video{{width:100%}}
button{{font-size:16px;margin:8px 8px 0 0;padding:8px 14px}}</style></head>
<body><h1>Сэжигтэй үйлдлүүд</h1><p><a href="/footfall">Хүний урсгал →</a></p>{body}</body></html>"""


def make_handler(root: Path, password: str, footfall: Path | None = None) -> type[BaseHTTPRequestHandler]:
    footfall = footfall or root / "footfall"

    class Handler(BaseHTTPRequestHandler):
        def authorised(self) -> bool:
            sent = self.headers.get("Authorization", "")
            try:
                given = base64.b64decode(sent.removeprefix("Basic "), validate=True).decode().partition(":")[2]
            except ValueError:
                given = ""
            if sent.startswith("Basic ") and hmac.compare_digest(given.encode(), password.encode()):
                return True
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="shop"')
            self.end_headers()
            return False

        def send(self, status: int, body: bytes, kind: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if not self.authorised():
                return
            if self.path == "/":
                return self.send(200, page(read_alerts(root)).encode(), "text/html; charset=utf-8")
            url = urlparse(self.path)
            if url.path == "/footfall":
                start, end, by = parse_span(parse_qs(url.query), datetime.now())
                return self.send(200, footfall_page(footfall, start, end, by).encode(), "text/html; charset=utf-8")
            clip = clip_path(root, self.path.removeprefix("/clips/")) if self.path.startswith("/clips/") else None
            if not clip:
                return self.send(404, b"not found", "text/plain")
            # shortcut: whole file, no Range requests; fine for 15 s clips, add Range for long ones.
            self.send(200, clip.read_bytes(), "video/mp4")

        def do_POST(self) -> None:
            if not self.authorised():
                return
            # The browser resends Basic auth from any site's form: accept posts from this page only.
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc != self.headers.get("Host"):
                return self.send(403, b"forbidden", "text/plain")
            length = min(int(self.headers.get("Content-Length") or 0), 4096)
            form = parse_qs(self.rfile.read(length).decode(errors="replace"))
            clip, verdict = form.get("clip", [""])[0], form.get("verdict", [""])[0]
            if self.path != "/feedback" or verdict not in VERDICTS or not clip_path(root, clip):
                return self.send(400, "Буруу хүсэлт".encode(), "text/plain; charset=utf-8")
            with (root / "feedback.csv").open("a", newline="", encoding="utf-8") as out:
                csv.writer(out).writerow([clip, verdict, time.strftime("%Y-%m-%d %H:%M:%S")])
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()

    return Handler


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True, help="the same folder clip_worker.py uses")
    ap.add_argument("--host", default="127.0.0.1", help="put HTTPS (e.g. Caddy) in front; Basic auth over plain HTTP leaks the password")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--footfall", type=Path, help="footfall_run.py's --out folder (default: <root>/footfall)")
    args = ap.parse_args()
    password = os.environ.get("DASHBOARD_PASSWORD", "")
    if len(password) < 12:
        print("set DASHBOARD_PASSWORD (12+ characters): the page shows customer video", file=sys.stderr)
        return 1
    print(f"dashboard on http://{args.host}:{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), make_handler(args.root, password, args.footfall)).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
