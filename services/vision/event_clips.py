"""Short clips of suspicious moments to Supabase Storage, cut from the DVR's own recording.

detect.py calls EventClips.event() when a person's score reaches CLIP_SCORE (a hiding move or the action model;
10 is theft). DVR_LAG_S after the moment's end, ffmpeg copies BEFORE_S + AFTER_S of that channel from the DVR's
playback, without decoding (almost no CPU on a busy PC), and the clip plus a JSON of the event go to the private
bucket event-clips:
    event-clips/<shop>/<YYYY-MM-DD>/ch<N>-<HHMMSS>-<track>.mp4 and .json ("label": null, for the team to fill in)
On only with supabase.txt (cloud_upload.py), ffmpeg on PATH and a Dahua live URL
(rtsp://.../cam/realmonitor?channel=N&subtype=M); otherwise detect.py runs as before. The bucket and its policy:
docs/supabase-setup.md. The clip times are this PC's clock: keep the DVR's clock right (NTP) or the clip misses.

By hand, a stretch of one channel saved on this PC only (nothing is uploaded):
    python event_clips.py 2026-12-16T10:00:00 3600 --channel 1          # -> clips/ch1-20261216-100000.mp4
    python event_clips.py 2026-12-16T10:00:00 3600 --channel 1 --main   # main stream: sharper, ~5x bigger
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path

from cloud_upload import load_config, put

APP = Path(__file__).resolve().parent
BUCKET = "event-clips"
QUEUE = APP / "clip_queue"
QUEUE_MAX = 50  # clips (~1.5 MB each on the substream) waiting for the internet
BEFORE_S, AFTER_S = 10, 10
DVR_LAG_S = 20  # the DVR writes its recording in blocks: asking for the last seconds at once gets a short clip
CLIP_SCORE = 7  # a hiding move or the action model (score.py); 10 is theft
TRACK_GAP_S = 60  # one clip per person a minute
DAY_MAX = 100  # clips a day per camera: the free plan's 1 GB holds about a week of a busy camera at this cap
_lock = threading.Lock()  # one upload run at a time


def playback_url(live: str, start: datetime, seconds: float, channel: int | None = None, main: bool = False) -> str:
    """The Dahua playback URL of the live one: same login and channel, from start for seconds."""
    if "/cam/realmonitor" not in live:
        raise ValueError("not a Dahua live URL (.../cam/realmonitor?channel=N&subtype=M)")
    url = live.replace("/cam/realmonitor", "/cam/playback")
    if channel is not None:
        url = re.sub(r"channel=\d+", f"channel={channel}", url)
    if main:
        url = re.sub(r"subtype=\d+", "subtype=0", url)
    end = start + timedelta(seconds=seconds)
    return f"{url}{'&' if '?' in url else '?'}starttime={start:%Y_%m_%d_%H_%M_%S}&endtime={end:%Y_%m_%d_%H_%M_%S}"


def cut(url: str, seconds: float, out: Path) -> bool:
    """Copies seconds of the DVR's recording to out (MP4, no sound). The DVR plays back at about real time."""
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-rtsp_transport", "tcp", "-i", url,
           "-t", str(seconds), "-c", "copy", "-an", "-movflags", "+faststart", str(out)]
    try:
        done = subprocess.run(cmd, capture_output=True, timeout=seconds * 3 + 60,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return False
    if done.returncode:
        print(f"event clip: ffmpeg failed: {done.stderr.decode(errors='replace')[-300:]}", file=sys.stderr)
    return done.returncode == 0 and out.exists() and out.stat().st_size > 0


def queue_clip(mp4: Path, meta: dict) -> None:
    """The clip is already in QUEUE; writes its JSON and drops the oldest beyond QUEUE_MAX."""
    mp4.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    for old in sorted(QUEUE.glob("*.json"))[:-QUEUE_MAX]:
        old.unlink(missing_ok=True)
        old.with_suffix(".mp4").unlink(missing_ok=True)


def send_queue(cfg: dict) -> int:
    """Uploads queued clips oldest first; stops at the first failure (still offline). Returns how many went."""
    sent = 0
    for meta_file in sorted(QUEUE.glob("*.json")) if QUEUE.exists() else []:
        mp4 = meta_file.with_suffix(".mp4")
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        if mp4.exists():
            put(cfg, meta["path"] + ".mp4", mp4.read_bytes(), "video/mp4")
        put(cfg, meta["path"] + ".json", json.dumps(meta, ensure_ascii=False, indent=1).encode(), "application/json")
        mp4.unlink(missing_ok=True)
        meta_file.unlink(missing_ok=True)
        sent += 1
    return sent


def _send(cfg: dict) -> None:
    if not _lock.acquire(blocking=False):
        return  # another thread is uploading; it takes this clip too, or the next one does
    try:
        send_queue(cfg)
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        code = getattr(err, "code", "")
        hint = " (check the event-clips bucket in docs/supabase-setup.md)" if code in (400, 401, 403) else ""
        print(f"event clip: upload failed, kept in clip_queue ({type(err).__name__} {code}){hint}", file=sys.stderr)
    finally:
        _lock.release()


class EventClips:
    def __init__(self, live: str, camera: str, cfg: dict):
        self.live, self.camera, self.cfg = live, camera, {**cfg, "bucket": BUCKET}
        self.last: dict = {}  # track id -> time.monotonic() of its last clip
        self.day, self.count = "", 0

    @classmethod
    def start(cls, source: str, camera: str) -> "EventClips | None":
        """None (clips off) without supabase.txt, ffmpeg or a Dahua live URL; else sends what an earlier run queued."""
        cfg = load_config()
        if cfg is None or "/cam/realmonitor" not in source or not shutil.which("ffmpeg"):
            return None
        clips = cls(source, camera, cfg)
        threading.Thread(target=_send, args=(clips.cfg,), daemon=True).start()
        return clips

    def event(self, track: int, score: int, signals: list[str], at: datetime | None = None) -> bool:
        """Cuts and uploads a clip around now in the background. False when this person or this day had enough."""
        at = at or datetime.now()
        if time.monotonic() - self.last.get(track, -1e9) < TRACK_GAP_S:
            return False
        if at.strftime("%Y-%m-%d") != self.day:
            self.day, self.count = at.strftime("%Y-%m-%d"), 0
        if self.count >= DAY_MAX:
            return False
        self.last[track] = time.monotonic()
        self.count += 1
        # Not a daemon: a detect.py that stops (stream dropped) still finishes the clip before it exits.
        threading.Thread(target=self._save, args=(at, track, score, signals)).start()
        return True

    def _save(self, at: datetime, track: int, score: int, signals: list[str]) -> None:
        time.sleep(AFTER_S + DVR_LAG_S)
        start, seconds = at - timedelta(seconds=BEFORE_S), BEFORE_S + AFTER_S
        name = f"ch{self.camera or 'x'}-{at:%H%M%S}-{track}"
        mp4 = QUEUE / f"{at:%Y%m%d}-{name}.mp4"
        if not cut(playback_url(self.live, start, seconds), seconds, mp4):
            print(f"event clip: could not cut {name} from the DVR", file=sys.stderr)
            return
        queue_clip(mp4, {"path": f"{self.cfg['shop']}/{at:%Y-%m-%d}/{name}", "shop": self.cfg["shop"],
                         "camera": self.camera, "track": track, "at": at.isoformat(timespec="seconds"),
                         "clip_start": start.isoformat(timespec="seconds"), "seconds": seconds,
                         "score": score, "signals": signals, "label": None})
        _send(self.cfg)


def main() -> int:
    ap = argparse.ArgumentParser(description="Save a stretch of one DVR channel's recording on this PC.")
    ap.add_argument("start", type=datetime.fromisoformat, help="DVR time, e.g. 2026-12-16T10:00:00")
    ap.add_argument("seconds", type=float, help="how long, e.g. 3600 for an hour")
    ap.add_argument("--channel", type=int, help="DVR channel (default: the one in camera.txt)")
    ap.add_argument("--main", action="store_true", help="main stream (subtype=0) instead of camera.txt's")
    ap.add_argument("--camera-file", type=Path, default=APP / "camera.txt", help="file with the live RTSP URL")
    ap.add_argument("--out", type=Path, help="MP4 to write (default: clips/ch<N>-<start>.mp4)")
    args = ap.parse_args()
    if not shutil.which("ffmpeg"):
        print("ffmpeg is not on PATH (Windows: winget install ffmpeg)", file=sys.stderr)
        return 1
    live = args.camera_file.read_text(encoding="utf-8").strip()
    url = playback_url(live, args.start, args.seconds, args.channel, args.main)
    channel = args.channel or (re.findall(r"channel=(\d+)", live) or ["x"])[0]
    out = args.out or APP / "clips" / f"ch{channel}-{args.start:%Y%m%d-%H%M%S}.mp4"
    print(f"copying {args.seconds:.0f} s of channel {channel} from {args.start} (takes about as long) -> {out}")
    if not cut(url, args.seconds, out):
        print("failed: is the DVR reachable, and did it record then?", file=sys.stderr)
        return 1
    print(f"saved {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
