"""Cloud worker: runs detect.py on each event clip the ISUP gateway drops, keeps only suspicious clips.

Folder layout under --root (the gateway and dashboard.py use the same one):
  inbox/<camera>_<YYYYmmddTHHMMSS>.mp4   clip from the DVR; the time is the clip's first frame (DVR clock).
                                         The gateway writes <name>.part and renames it when complete.
  zones/<camera>.json                    shelf outline from pick_zone.py
  alerts/                                suspicious clips, deleted after --keep-days
  alerts.jsonl                           one line per suspicious clip, read by dashboard.py
Clips with nothing suspicious are deleted right after analysis: customer video leaves the server.
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

DETECT = Path(__file__).with_name("detect.py")


def parse_clip_name(path: Path) -> tuple[str, datetime]:
    """'cam1_20261209T140305.mp4' -> ('cam1', 2026-12-09 14:03:05). Raises ValueError for any other name."""
    camera, _, stamp = path.stem.rpartition("_")
    if not camera:
        raise ValueError(f"clip name needs <camera>_<YYYYmmddTHHMMSS>: {path.name}")
    return camera, datetime.strptime(stamp, "%Y%m%dT%H%M%S")


def alert_events(lines: list[str]) -> list[dict]:
    """The events worth an owner's look: hiding an item, or a watchlist face."""
    events = []
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue  # detect.py prints only JSON to stdout, but never trust a line blindly
        if isinstance(event, dict) and (str(event.get("event", "")).startswith("suspicious:") or event.get("event") == "watchlist"):
            events.append(event)
    return events


def prune(alerts: Path, keep_days: float, now: float) -> None:
    for clip in alerts.glob("*.mp4"):
        if now - clip.stat().st_mtime > keep_days * 86400:
            clip.unlink()


def handle(clip: Path, root: Path, extra: list[str]) -> None:
    try:
        camera, start = parse_clip_name(clip)
    except ValueError as err:
        print(err, file=sys.stderr)
        clip.unlink()  # unknown footage: never keep it around
        return
    zone = root / "zones" / f"{camera}.json"
    if not zone.exists():
        print(f"{clip.name}: no zone for camera {camera} (run pick_zone.py), clip deleted", file=sys.stderr)
        clip.unlink()
        return
    # shortcut: a new process per clip reloads the models (~1-2 s); keep one process alive if clips queue up.
    run = subprocess.run(
        [sys.executable, str(DETECT), str(clip), "--zone", str(zone), "--clip-start", start.isoformat(), *extra],
        capture_output=True, text=True, timeout=600,
    )
    if run.returncode != 0:
        print(f"{clip.name}: detect.py failed: {run.stderr.strip()[-300:]}", file=sys.stderr)
    events = alert_events(run.stdout.splitlines())
    if not events:
        clip.unlink()
        return
    kept = root / "alerts" / clip.name
    clip.replace(kept)
    with (root / "alerts.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps({"clip": kept.name, "camera": camera, "events": events}, ensure_ascii=False) + "\n")
    print(f"{clip.name}: {len(events)} suspicious event(s), kept", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True, help="folder with inbox/, zones/, alerts/")
    ap.add_argument("--keep-days", type=float, default=30, help="delete suspicious clips older than this")
    ap.add_argument("--once", action="store_true", help="handle what is in inbox/ now, then exit")
    args, extra = ap.parse_known_args()  # anything else (--rate, --watchlist, ...) goes to detect.py
    for sub in ("inbox", "zones", "alerts"):
        (args.root / sub).mkdir(parents=True, exist_ok=True)
    while True:
        prune(args.root / "alerts", args.keep_days, time.time())
        for clip in sorted((args.root / "inbox").glob("*.mp4")):
            try:
                handle(clip, args.root, extra)
            except (OSError, subprocess.TimeoutExpired) as err:
                print(f"{clip.name}: {err}", file=sys.stderr)
                clip.unlink(missing_ok=True)  # a clip that breaks the worker must not block the queue
        if args.once:
            return 0
        time.sleep(2)


if __name__ == "__main__":
    sys.exit(main())
