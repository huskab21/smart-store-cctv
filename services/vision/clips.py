"""Short clips around what the theft watch saw, sent to the team's private Supabase bucket to label and train on.

Off unless supabase.txt sits next to this file (see cloud_upload.py) and the camera is a live stream. Each camera
records into clips/ch<N>/ and uploads to theft-clips/<shop>/ch<N>/<YYYY-MM-DD>/<HHMMSS>-<kind>.mp4 + .json:
    theft        the score reached 10
    suspicious   a hiding movement (rules or action model) under 10 points
    normal       someone took an item and nothing followed: a few a day, the model needs ordinary shopping too
The kind is what the program thought, not the truth: "label" in the .json is null until a person watched the clip.
Frames come from the stream's own thread (LiveCapture.on_frame), so a clip has 10 pictures a second even when the
PC analyses one. Clips wait on the disk until they are sent. Bucket and policy: docs/supabase-setup.md.
"""

import json
import sys
import threading
import time
import urllib.error
from collections import deque
from pathlib import Path

import cv2

import cloud_upload

APP = Path(__file__).resolve().parent
BUCKET = "theft-clips"
FPS = 10  # the action model learns from 10 poses a second
BEFORE_S, AFTER_S, MAX_S = 8, 8, 40  # seconds before the first event, after the last one, and at most in one clip
MAX_WIDTH = 800  # a DVR substream as it is; a bigger picture is shrunk
KINDS = ("normal", "suspicious", "theft")  # a clip is named after the worst thing in it
# Per camera. A clip is ~2 MB and the free Supabase plan holds 1 GB: 9 cameras at these limits send ~300 MB a day at most.
DAY_MAX = {"normal": 2, "suspicious": 5, "theft": 10}
NORMAL_GAP_S = 2 * 3600  # so the few normal clips are not all from the morning
KEEP_MB = 500  # unsent clips per camera; past this the oldest go
UPLOAD_EVERY_S, RETRY_S = 60, 600
PART = "recording.part.mp4"  # one per camera, overwritten: a killed detect.py leaves no pile of halves
COUNTS = "counts.txt"


def open_writer(path: Path, size: tuple[int, int]) -> cv2.VideoWriter:
    """H.264 where Windows can make it (browsers and the Supabase preview play it), else MPEG-4 Part 2 (VLC only)."""
    if sys.platform == "win32":
        writer = cv2.VideoWriter(str(path), cv2.CAP_MSMF, cv2.VideoWriter_fourcc(*"H264"), FPS, size)
        if writer.isOpened():
            return writer
    # shortcut: a Mac or Linux box writes mp4v, which no browser plays; add an H.264 writer there when one runs the watch.
    return cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, size)


def kind_of(event: str) -> str | None:
    if event == "theft":
        return "theft"
    if event.startswith(("suspicious:", "model:")):
        return "suspicious"
    return "normal" if event == "picked" else None


class ClipSaver:
    """add() every frame of the stream (its thread), mark() every event (the analysis). Trouble here is only printed."""

    def __init__(self, folder: Path, shop: str, camera: str):
        self.folder, self.shop, self.camera = folder, shop, camera
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.before: deque = deque()  # (t, picture) of the last BEFORE_S seconds
        self.slot = -1  # tenth of a second of the last frame kept
        self.wall = 0.0  # wall clock at t = 0
        self.writer = None
        self.kind = self.began = ""  # the worst thing in the clip, and the kind that started it
        self.events: list[dict] = []
        self.first_t = self.until_t = 0.0
        self.written = 0
        try:
            self.counts = json.loads((folder / COUNTS).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.counts = {}

    def add(self, frame, t: float) -> None:
        if int(t * FPS) == self.slot:
            return
        self.slot = int(t * FPS)
        height, width = frame.shape[:2]
        size = (min(width, MAX_WIDTH) // 2 * 2, round(height * min(1, MAX_WIDTH / width)) // 2 * 2)  # video needs even sides
        if size != (width, height):
            frame = cv2.resize(frame, size)
        with self.lock:
            self.wall = time.time() - t
            if self.writer is None:
                self.before.append((t, frame))
                while self.before[0][0] < t - BEFORE_S:
                    self.before.popleft()
                return
            try:
                self._write(frame, t)
                if t >= self.until_t or t - self.first_t >= MAX_S:
                    self._finish()
            except (OSError, cv2.error) as err:
                self._drop(err)

    def mark(self, t: float, event: str) -> None:
        kind = kind_of(event)
        with self.lock:
            if self.writer is None:
                if kind is None or not self.before or not self._allowed(kind):
                    return
                try:
                    self._begin(kind)
                except (OSError, cv2.error) as err:
                    self._drop(err)
                    return
                self.until_t = t + AFTER_S
            elif kind and KINDS.index(kind) >= KINDS.index(self.kind):
                self.kind, self.until_t = kind, t + AFTER_S
            self.events.append({"s": round(max(0.0, t - self.first_t), 1), "event": event})

    def close(self) -> None:
        """The stream ended: keep what was recorded so far."""
        with self.lock:
            if self.writer is not None:
                try:
                    self._finish()
                except (OSError, cv2.error) as err:
                    self._drop(err)

    def _allowed(self, kind: str) -> bool:
        if self.counts.get("day") != time.strftime("%Y-%m-%d"):
            self.counts = {"day": time.strftime("%Y-%m-%d"), "normal_at": self.counts.get("normal_at", 0)}
        if kind == "normal" and time.time() - self.counts["normal_at"] < NORMAL_GAP_S:
            return False
        return self.counts.get(kind, 0) < DAY_MAX[kind]

    def _begin(self, kind: str) -> None:
        height, width = self.before[0][1].shape[:2]
        self.writer = open_writer(self.folder / PART, (width, height))
        if not self.writer.isOpened():
            raise OSError("cannot write the clip")
        self.kind, self.events, self.written, self.first_t = kind, [], 0, self.before[0][0]
        self.began = kind
        for t, frame in self.before:
            self._write(frame, t)
        self.before.clear()

    def _write(self, frame, t: float) -> None:
        """Repeats the picture where the camera sent too few, so the clip always plays at real speed."""
        while self.written <= round((t - self.first_t) * FPS):
            self.writer.write(frame)
            self.written += 1

    def _finish(self) -> None:
        self.writer.release()
        self.writer = None
        started = time.localtime(self.wall + self.first_t)
        video = self.folder / f"{time.strftime('%Y%m%d-%H%M%S', started)}-{self.kind}.mp4"
        (self.folder / PART).replace(video)
        # Counted as it began: a suspicious clip that grew into a theft still uses up a suspicious place,
        # or clips that start under one limit and end under another would never stop coming.
        self.counts[self.began] = self.counts.get(self.began, 0) + 1
        if self.began == "normal":
            self.counts["normal_at"] = time.time()
        (self.folder / COUNTS).write_text(json.dumps(self.counts), encoding="utf-8")
        meta = {"shop": self.shop, "camera": self.camera, "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z", started),
                "kind": self.kind, "events": self.events, "label": None,
                "path": f"{self.shop}/ch{self.camera}/{time.strftime('%Y-%m-%d/%H%M%S', started)}-{self.kind}"}
        # The .json appears last and whole: the uploader goes by it, so it never sends a half-written clip.
        tmp = video.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta), encoding="utf-8")
        tmp.replace(video.with_suffix(".json"))

    def _drop(self, err: Exception) -> None:
        """A full disk or a broken codec costs this clip, never the theft watch."""
        self.writer = None
        print(f"clips: clip lost ({type(err).__name__}: {err})", file=sys.stderr)


def upload(folder: Path, cfg: dict) -> int:
    """Sends every finished clip, oldest first, and deletes what arrived. Returns how many went."""
    sent = 0
    for meta_file in sorted(folder.glob("*.json")):
        video = meta_file.with_suffix(".mp4")
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        if video.exists():
            cloud_upload.put({**cfg, "bucket": BUCKET}, meta["path"] + ".mp4", video.read_bytes(), "video/mp4")
            cloud_upload.put({**cfg, "bucket": BUCKET}, meta["path"] + ".json", json.dumps(meta, indent=1).encode(), "application/json")
            video.unlink()
            sent += 1
        meta_file.unlink()
    return sent


def trim(folder: Path, keep_mb: float = KEEP_MB) -> None:
    """A long outage must not fill the shop PC's disk."""
    videos = [m.with_suffix(".mp4") for m in sorted(folder.glob("*.json"))]
    sizes = [v.stat().st_size if v.exists() else 0 for v in videos]
    left = sum(sizes)
    for video, size in zip(videos, sizes):
        if left <= keep_mb * 1e6:
            return
        video.unlink(missing_ok=True)
        video.with_suffix(".json").unlink(missing_ok=True)
        left -= size


def upload_forever(folder: Path, cfg: dict) -> None:
    while True:
        wait = UPLOAD_EVERY_S
        try:
            upload(folder, cfg)
        except (OSError, ValueError, KeyError) as err:  # URLError, HTTPError and timeouts are OSErrors
            wait = RETRY_S
            # The key is never printed. Storage puts the reason (no bucket, policy) in the answer's body.
            detail = getattr(err, "body", b"").decode(errors="replace")
            print(f"clips: not sent, kept on the disk ({type(err).__name__} {getattr(err, 'code', '')} {detail})", file=sys.stderr)
        try:
            trim(folder)
        except OSError as err:
            print(f"clips: {err}", file=sys.stderr)
        time.sleep(wait)


def start(camera: str) -> ClipSaver | None:
    """The saver with its uploader running, or None when supabase.txt is not set up."""
    camera = cloud_upload.safe(camera or "1")
    try:
        cfg = cloud_upload.load_config(APP / "supabase.txt")
        if cfg is None:
            return None
        saver = ClipSaver(APP / "clips" / f"ch{camera}", cfg["shop"], camera)
    except (OSError, ValueError) as err:
        print(f"clips: off ({type(err).__name__}: {err})", file=sys.stderr)
        return None
    # Daemon: a clip still on its way when detect.py stops stays on the disk and goes at the next start.
    threading.Thread(target=upload_forever, args=(saver.folder, cfg), daemon=True).start()
    return saver
