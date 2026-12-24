"""Footfall: people crossing a painted line, people visible right now, and totals for any time span.

Four separate numbers, never added together:
- visible: people the camera sees at this moment, with perceived gender (now-<camera>.json, rewritten each second)
- passed: people who walked through the picture, one row per person when they leave it (no line needed)
- crossings: people who crossed the line in / out (every camera, e.g. the 3rd-floor stairs)
- entered: "in" crossings of the cameras whose role is "entrance" only: the shop's footfall

Only counts are kept: one JSON line per crossing or passer (time, camera, role, direction "in" / "out" / "passed",
perceived gender or "unknown").
No pictures, faces, face numbers or track ids are written.
"""

import json
import os
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import supervision as sv
from trackers import ByteTrackTracker

ROLES = ("entrance", "floor")
GENDERS = ("male", "female", "unknown")
BUCKETS = {"hour": "%Y-%m-%d %H:00", "day": "%Y-%m-%d", "month": "%Y-%m"}
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
# A track must be seen on the new side this many analysed frames before the crossing counts (supervision checks the
# destination side only): stops a person standing on the line from counting in, out, in.
CROSS_FRAMES = 2
# Perceived gender needs this many face reads and a mean this far from 0.5, else "unknown".
# shortcut: 2 reads and 0.2 are guesses, not measured on Mongolian faces; tune them on a labelled clip.
MIN_VOTES, MIN_MARGIN = 2, 0.2
# A person counts as "passed" once unseen this long, and only if seen in this many analysed frames (drops flickers).
# shortcut: a person hidden longer than LOST_S (behind a pillar) and found again counts twice; tune on a real clip.
LOST_S, MIN_FRAMES = 3.0, 3


def make_tracker(frame_rate: float, conf: float) -> ByteTrackTracker:
    """ByteTrack that starts a track from any detection footfall keeps. Its defaults (0.7 to start a track) left half
    the people of a busy top-down clip untracked, so they never counted: 8 of ~19 crossings, 17 with these values."""
    return ByteTrackTracker(frame_rate=frame_rate, track_activation_threshold=conf,
                            high_conf_det_threshold=min(conf + 0.1, 0.9))


def parse_line(text: str, width: int, height: int) -> sv.LineZone:
    """'x1,y1,x2,y2' as shares of the picture (0..1) -> a LineZone that counts the feet (bottom centre of the box)."""
    numbers = [float(n) for n in text.split(",")]
    if len(numbers) != 4 or not all(0 <= n <= 1 for n in numbers):
        raise ValueError("--line needs 4 numbers 0..1: x1,y1,x2,y2")
    x1, y1, x2, y2 = numbers
    if (x1, y1) == (x2, y2):
        raise ValueError("--line start and end are the same point")
    return sv.LineZone(start=sv.Point(x1 * width, y1 * height), end=sv.Point(x2 * width, y2 * height),
                       triggering_anchors=(sv.Position.BOTTOM_CENTER,), minimum_crossing_threshold=CROSS_FRAMES)


def crossings(line: sv.LineZone, people: sv.Detections, swap: bool = False) -> list[tuple[int, str]]:
    """(track id, "in" / "out") for each tracked person who crossed on this frame. swap: the camera sees it mirrored."""
    if not len(people):
        return []
    went_in, went_out = line.trigger(people)
    if swap:
        went_in, went_out = went_out, went_in
    return [(int(track), "in" if a else "out") for track, a, b in zip(people.tracker_id, went_in, went_out) if a or b]


class GenderVotes:
    """Each track's face reads (probability of male, 0..1) until it crosses; then one answer and the reads are dropped."""

    def __init__(self) -> None:
        self.reads: dict[int, list[float]] = defaultdict(list)

    def add(self, track: int, p_male: float) -> None:
        self.reads[track].append(p_male)

    def answer(self, track: int) -> str:
        reads = self.reads.get(track, [])
        if len(reads) < MIN_VOTES:
            return "unknown"
        mean = float(np.mean(reads))
        if abs(mean - 0.5) < MIN_MARGIN:
            return "unknown"
        return "male" if mean > 0.5 else "female"

    def forget(self, keep: set[int]) -> None:
        """Drop the reads of tracks no longer seen."""
        for track in [t for t in self.reads if t not in keep]:
            del self.reads[track]


class Passers:
    """Tracks in the picture; gone() hands back each one once, after it has been unseen for LOST_S seconds."""

    def __init__(self) -> None:
        self.last: dict[int, float] = {}
        self.frames: dict[int, int] = defaultdict(int)

    def see(self, tracks, now: float) -> None:
        for track in tracks:
            self.last[int(track)] = now
            self.frames[int(track)] += 1

    def gone(self, now: float) -> list[int]:
        done = [t for t, seen in self.last.items() if now - seen >= LOST_S]
        for track in done:
            del self.last[track]
        return [t for t in done if self.frames.pop(t) >= MIN_FRAMES]


class EventLog:
    """footfall-YYYY-MM.jsonl (one line per crossing) and now-<camera>.json (people visible) in one folder."""

    def __init__(self, folder: Path, camera: str, role: str) -> None:
        if role not in ROLES:
            raise ValueError(f"role must be one of {ROLES}")
        if not camera or camera != Path(camera).name:
            raise ValueError("camera name must be a plain name, e.g. door or floor3")
        self.folder, self.camera, self.role = folder, camera, role
        folder.mkdir(parents=True, exist_ok=True)

    def crossing(self, at: datetime, direction: str, gender: str) -> dict:
        row = {"at": at.strftime(TIME_FORMAT), "cam": self.camera, "role": self.role, "dir": direction,
               "gender": gender if gender in GENDERS else "unknown"}
        with (self.folder / f"footfall-{at:%Y-%m}.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")
        return row

    def now(self, at: datetime, genders: list[str]) -> None:
        """genders: one perceived gender per person visible now."""
        path = self.folder / f"now-{self.camera}.json"
        temp = path.with_suffix(".tmp")
        counts = {g: sum(1 for x in genders if (x if x in GENDERS else "unknown") == g) for g in GENDERS}
        temp.write_text(json.dumps({"at": at.strftime(TIME_FORMAT), "cam": self.camera, "role": self.role,
                                    "visible": len(genders), **counts}), encoding="utf-8")
        os.replace(temp, path)  # the dashboard never reads half a file


def read_crossings(folder: Path, start: datetime, end: datetime) -> list[dict]:
    """Crossings with start <= at < end, from the monthly files that span it. Broken lines are skipped."""
    rows = []
    month = start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while month < end:
        path = folder / f"footfall-{month:%Y-%m}.jsonl"
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    row = json.loads(line)
                    at = datetime.strptime(row["at"], TIME_FORMAT)
                except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                    continue
                if start <= at < end:
                    rows.append({**row, "_at": at})
        month = (month + timedelta(days=32)).replace(day=1)
    return rows


def summarize(rows: list[dict], by: str) -> list[dict]:
    """Per time bucket (hour / day / month) and camera: in, out, passed, and the perceived gender of those passed."""
    if by not in BUCKETS:
        raise ValueError(f"by must be one of {tuple(BUCKETS)}")
    table: dict = {}
    for row in rows:
        key = (row["_at"].strftime(BUCKETS[by]), row.get("role", ""), row.get("cam", ""))
        cell = table.setdefault(key, {"bucket": key[0], "role": key[1], "cam": key[2], "in": 0, "out": 0,
                                      "passed": 0, "male": 0, "female": 0, "unknown": 0})
        direction = row.get("dir")
        if direction not in ("in", "out", "passed"):
            continue
        cell[direction] += 1
        if direction == "passed":
            cell[gender_of(row)] += 1
    return [table[k] for k in sorted(table)]


def totals(rows: list[dict]) -> dict:
    """The span's headline numbers: shop entries (entrance cameras only, with gender), floor crossings, and people
    who passed through any camera's picture (with gender)."""
    entered = [r for r in rows if r.get("role") == "entrance" and r.get("dir") == "in"]
    floor = [r for r in rows if r.get("role") == "floor" and r.get("dir") in ("in", "out")]
    passed = [r for r in rows if r.get("dir") == "passed"]
    return {"entered": len(entered), "floor_crossings": len(floor),
            **{g: sum(1 for r in entered if gender_of(r) == g) for g in GENDERS},
            "passed": len(passed), **{f"passed_{g}": sum(1 for r in passed if gender_of(r) == g) for g in GENDERS}}


def gender_of(row: dict) -> str:
    return row.get("gender") if row.get("gender") in GENDERS else "unknown"


def read_now(folder: Path, max_age_s: float = 30, now: datetime | None = None) -> list[dict]:
    """Each camera's people visible now; a file older than max_age_s means that camera's counter is not running."""
    now = now or datetime.now()
    cameras = []
    for path in sorted(folder.glob("now-*.json")):
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
            age = (now - datetime.strptime(row["at"], TIME_FORMAT)).total_seconds()
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            continue
        cameras.append({**row, "fresh": age <= max_age_s})
    return cameras
