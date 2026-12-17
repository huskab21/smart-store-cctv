"""Cutting a stretch of a Dahua DVR's recording, in the DVR's own time, and a folder queue of clips for Supabase.

ffmpeg copies the DVR's playback without decoding (almost no CPU on a busy PC). The DVR's clock is often off from
this PC's: dvr_clock() reads it over the DVR's HTTP API with the RTSP URL's login. Used by daily_hour.py.
"""

import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from cloud_upload import put

QUEUE_MAX = 60  # clips waiting for the internet: five evenings of twelve pieces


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
        print(f"ffmpeg failed: {done.stderr.decode(errors='replace')[-300:]}", file=sys.stderr)
    return done.returncode == 0 and out.exists() and out.stat().st_size > 0


def queue_clip(mp4: Path, meta: dict, queue: Path) -> None:
    """The clip is already in the queue folder; writes its JSON and drops the oldest beyond QUEUE_MAX."""
    mp4.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    for old in sorted(queue.glob("*.json"))[:-QUEUE_MAX]:
        old.unlink(missing_ok=True)
        old.with_suffix(".mp4").unlink(missing_ok=True)


def send_queue(cfg: dict, queue: Path) -> int:
    """Uploads queued clips oldest first; stops at the first failure (still offline). Returns how many went."""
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

