"""One busy hour a day of one DVR channel to Supabase, for training (two-week pilot from 2026-12-17).

    python daily_hour.py                     # the last evening not sent yet (today's once 20:30 has passed)
    python daily_hour.py --date 2026-12-17   # that evening, even if it went already

Picks the hour inside WINDOW with the most people walking in (the "enter" lines of logs/detect-ch<N>.log; 18:30
when the log has none), cuts it from the DVR's recording in SEGMENT_S pieces (the free plan takes at most 50 MB a
file) with ffmpeg, without decoding, and uploads them to the private bucket daily-hours:
    daily-hours/<shop>/<YYYY-MM-DD>/ch1-1830-00.mp4 ... ch1-1830-11.mp4, each with a .json
Times are the shop's (this PC's clock); the DVR is asked in its own time (event_clips.dvr_clock). Copying an hour
takes about an hour. Pieces that do not go up (no internet) wait in hour_queue/ and go with the next run.
windows/daily-hour.bat runs it; Task Scheduler starts it at 20:40 and at log-in (docs/supabase-setup.md).
The team downloads and deletes with fetch_hours.py.
"""

import argparse
import json
import shutil
import sys
import urllib.error
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from cloud_upload import load_config
from event_clips import cut, dvr_clock, playback_url, queue_clip, send_queue
from multi_cam import channel_url

APP = Path(__file__).resolve().parent
BUCKET = "daily-hours"
CHANNEL = 1
WINDOW = (18, 20)  # the hour is taken from 18:00-20:00, the shop's busy evening
READY_AT = timedelta(hours=20, minutes=30)  # after the window, with room for the DVR to finish writing it
SEGMENT_S = 300
QUEUE = APP / "hour_queue"
DONE = APP / "daily_hour_done.txt"  # one line per evening already cut: YYYY-MM-DD


def candidates(day: date) -> list[datetime]:
    """The hours to choose from: 18:00, 18:30, 19:00 (each a full hour inside WINDOW)."""
    first = datetime(day.year, day.month, day.day, WINDOW[0])
    return [first + timedelta(minutes=30 * i) for i in range((WINDOW[1] - WINDOW[0]) * 2 - 1)]


def busiest_start(log: Path, day: date) -> datetime:
    """The candidate hour with the most "enter" events in detect.py's log; the middle one on a tie or no log."""
    starts = candidates(day)
    counts: Counter = Counter()
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []
    for line in lines:
        if '"enter"' not in line:
            continue
        try:
            at = datetime.strptime(json.loads(line)["at"], "%Y-%m-%d %H:%M:%S")
        except (ValueError, KeyError, TypeError):
            continue
        for start in starts:
            if start <= at < start + timedelta(hours=1):
                counts[start] += 1
    middle = starts[len(starts) // 2]
    return max(starts, key=lambda s: (counts[s], s == middle))


def due_day(now: datetime) -> date:
    """Today once its window is over and written, else yesterday (a PC that was off at 20:40 catches up)."""
    today = now.date()
    return today if now - datetime(today.year, today.month, today.day) >= READY_AT else today - timedelta(days=1)


def cut_hour(live: str, start: datetime, channel: int, shop: str, offset: timedelta) -> bool:
    """Cuts the hour into QUEUE, piece by piece; False at the first piece the DVR would not give."""
    QUEUE.mkdir(exist_ok=True)
    for i in range(3600 // SEGMENT_S):
        at = start + timedelta(seconds=i * SEGMENT_S)
        name = f"ch{channel}-{start:%H%M}-{i:02d}"
        mp4 = QUEUE / f"{start:%Y%m%d}-{name}.mp4"
        if not cut(playback_url(live, at + offset, SEGMENT_S), SEGMENT_S, mp4):
            print(f"could not cut {name} ({at:%H:%M}) from the DVR", file=sys.stderr)
            return False
        queue_clip(mp4, {"path": f"{shop}/{start:%Y-%m-%d}/{name}", "shop": shop, "camera": str(channel),
                         "start": at.isoformat(timespec="seconds"), "seconds": SEGMENT_S,
                         "dvr_offset_s": offset.total_seconds(), "label": None}, QUEUE)
        print(f"{name}: {at:%H:%M} cut ({mp4.stat().st_size / 1e6:.1f} MB)", flush=True)
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="One busy evening hour of one DVR channel to Supabase.")
    ap.add_argument("--date", type=date.fromisoformat, help="the evening to send (default: the last one due)")
    ap.add_argument("--channel", type=int, default=CHANNEL)
    args = ap.parse_args()
    cfg = load_config()
    if cfg is None:
        print("Supabase is off: write the URL and key in supabase.txt (docs/supabase-setup.md)", file=sys.stderr)
        return 1
    cfg = {**cfg, "bucket": BUCKET}
    if not shutil.which("ffmpeg"):
        print("ffmpeg is not on PATH (winget install ffmpeg)", file=sys.stderr)
        return 1
    live = channel_url((APP / "camera.txt").read_text(encoding="utf-8").strip(), args.channel)
    day = args.date or due_day(datetime.now())
    done = DONE.read_text(encoding="utf-8").split() if DONE.exists() else []
    if args.date or day.isoformat() not in done:
        start = busiest_start(APP / "logs" / f"detect-ch{args.channel}.log", day)
        clock = dvr_clock(live)
        offset = timedelta(seconds=round((clock - datetime.now()).total_seconds())) if clock else timedelta(0)
        print(f"{day}: camera {args.channel}, {start:%H:%M}-{start + timedelta(hours=1):%H:%M}, "
              f"DVR clock {offset.total_seconds():+.0f} s" + ("" if clock else " (not read: this PC's time used)"), flush=True)
        if not cut_hour(live, start, args.channel, cfg["shop"], offset):
            return 1  # not marked done: the next run tries this evening again
        if day.isoformat() not in done:
            with DONE.open("a", encoding="utf-8") as f:
                f.write(day.isoformat() + "\n")
    try:
        sent = send_queue(cfg, QUEUE)
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        print(f"upload stopped, the rest waits in hour_queue ({type(err).__name__} {getattr(err, 'code', '')} "
              f"{getattr(err, 'body', b'').decode(errors='replace')})", file=sys.stderr)
        return 1
    print(f"uploaded {sent} pieces to {BUCKET}/{cfg['shop']}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
