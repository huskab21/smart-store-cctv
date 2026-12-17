"""Short clips of suspicious moments to Supabase Storage, cut from the DVR's own recording.

detect.py calls EventClips.event() when a person's score reaches CLIP_SCORE (a hiding move or the action model;
10 is theft). DVR_LAG_S after the moment's end, ffmpeg copies BEFORE_S + AFTER_S of that channel from the DVR's
playback, without decoding (almost no CPU on a busy PC), and the clip plus a JSON of the event go to the private
bucket event-clips:
    event-clips/<shop>/<YYYY-MM-DD>/ch<N>-<HHMMSS>-<track>.mp4 and .json ("label": null, for the team to fill in)
On only with supabase.txt (cloud_upload.py), ffmpeg on PATH and a Dahua live URL
(rtsp://.../cam/realmonitor?channel=N&subtype=M); otherwise detect.py runs as before. The bucket and its policy:
docs/supabase-setup.md.
The DVR's clock is often off from this PC's: the clip is asked for in the DVR's time, read from the DVR itself
(Dahua HTTP API, same login as RTSP) once an hour; if the DVR does not answer, this PC's time is used as is.
"""

import json
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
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
CLOCK_EVERY_S = 3600  # how often the DVR's clock is read again
DAY_MAX = 100  # clips a day per camera: the free plan's 1 GB holds about a week of a busy camera at this cap
_lock = threading.Lock()  # one upload run at a time


def playback_url(live: str, start: datetime, seconds: float) -> str:
    """The Dahua playback URL of the live one: same login, channel and stream, from start (DVR time) for seconds."""
    if "/cam/realmonitor" not in live:
        raise ValueError("not a Dahua live URL (.../cam/realmonitor?channel=N&subtype=M)")
    url = live.replace("/cam/realmonitor", "/cam/playback")
    end = start + timedelta(seconds=seconds)
    return f"{url}{'&' if '?' in url else '?'}starttime={start:%Y_%m_%d_%H_%M_%S}&endtime={end:%Y_%m_%d_%H_%M_%S}"


def dvr_clock(live: str, timeout: float = 5) -> datetime | None:
    """The DVR's own time from its HTTP API (port 80, the RTSP URL's login), or None when it does not answer."""
    parts = urllib.parse.urlsplit(live)
    if not parts.hostname:
        return None
    base = f"http://{parts.hostname}"
    logins = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    logins.add_password(None, base, urllib.parse.unquote(parts.username or ""), urllib.parse.unquote(parts.password or ""))
    opener = urllib.request.build_opener(urllib.request.HTTPDigestAuthHandler(logins))
    try:
        with opener.open(f"{base}/cgi-bin/global.cgi?action=getCurrentTime", timeout=timeout) as reply:
            text = reply.read(200).decode(errors="replace")
    except (OSError, ValueError):  # URLError, HTTPError (wrong login), timeout
        return None
    found = re.search(r"result=(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", text)
    return datetime.strptime(found.group(1), "%Y-%m-%d %H:%M:%S") if found else None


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


def queue_clip(mp4: Path, meta: dict, queue: Path | None = None) -> None:
    """The clip is already in the queue folder; writes its JSON and drops the oldest beyond QUEUE_MAX."""
    mp4.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    for old in sorted((queue or QUEUE).glob("*.json"))[:-QUEUE_MAX]:
        old.unlink(missing_ok=True)
        old.with_suffix(".mp4").unlink(missing_ok=True)


def send_queue(cfg: dict, queue: Path | None = None) -> int:
    """Uploads queued clips oldest first; stops at the first failure (still offline). Returns how many went."""
    queue = queue or QUEUE
    sent = 0
    for meta_file in sorted(queue.glob("*.json")) if queue.exists() else []:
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
        self.offset, self.offset_read = timedelta(0), -1e9  # DVR time - this PC's time; when it was last read

    def dvr_offset(self) -> timedelta:
        """DVR time - this PC's time, read from the DVR at most once an hour; the last known one if it does not answer."""
        if time.monotonic() - self.offset_read >= CLOCK_EVERY_S:
            self.offset_read = time.monotonic()
            clock = dvr_clock(self.live)
            if clock is None:
                print("event clip: cannot read the DVR's clock, using this PC's (clips may miss the moment)", file=sys.stderr)
            else:
                self.offset = timedelta(seconds=round((clock - datetime.now()).total_seconds()))
                print(f"event clip: DVR clock is {self.offset.total_seconds():+.0f} s from this PC's", file=sys.stderr)
        return self.offset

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
        offset = self.dvr_offset()
        start, seconds = at + offset - timedelta(seconds=BEFORE_S), BEFORE_S + AFTER_S
        name = f"ch{self.camera or 'x'}-{at:%H%M%S}-{track}"
        mp4 = QUEUE / f"{at:%Y%m%d}-{name}.mp4"
        if not cut(playback_url(self.live, start, seconds), seconds, mp4):
            print(f"event clip: could not cut {name} from the DVR", file=sys.stderr)
            return
        queue_clip(mp4, {"path": f"{self.cfg['shop']}/{at:%Y-%m-%d}/{name}", "shop": self.cfg["shop"],
                         "camera": self.camera, "track": track, "at": at.isoformat(timespec="seconds"),
                         "clip_start_dvr": start.isoformat(timespec="seconds"), "seconds": seconds,
                         "dvr_offset_s": offset.total_seconds(),
                         "score": score, "signals": signals, "label": None})
        _send(self.cfg)

