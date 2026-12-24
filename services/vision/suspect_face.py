"""The clearest pictures of a person, kept while they are tracked and saved when a theft is theirs (detect.py --suspects).

camera_monitor.py shows them. They stay on the shop's PC and are deleted after KEEP_DAYS, as docs/pilot/consent.md promises.

Only pixels the camera really saw: crops are enlarged, never "restored" by an AI model, which would draw a
believable face of somebody else. No clear face = the best picture of the whole person instead.
"""

import sys
import time
from pathlib import Path

import cv2
import numpy as np

from faces import find_face, frontal

KEEP = 3  # faces in one picture
GAP_S = 1.0  # two kept faces are at least this far apart, else all three are the same moment
FORGET_S = 60.0  # longer than detect.py's VERIFY_WAIT_S: a theft can be reported after the person has left
TILE_PX = 320
BODY_MAX_PX = 1280
KEEP_DAYS = 30
CLEAN_EVERY_S = 3600


def inside(x: float, y: float, box: np.ndarray) -> bool:
    return bool(box[0] <= x <= box[2] and box[1] <= y <= box[3])


class SuspectFaces:
    def __init__(self, detector, folder: Path, camera: str = ""):
        self.detector, self.folder, self.camera = detector, folder, camera or "1"
        self.cleaned = -float(CLEAN_EVERY_S)
        self.faces: dict[int, list[tuple[float, float, np.ndarray]]] = {}  # track -> [(score, time s, crop)], best first
        self.bodies: dict[int, tuple[float, np.ndarray]] = {}  # track -> (area, crop)
        self.seen: dict[int, float] = {}

    def see(self, frame: np.ndarray, tracks, boxes: np.ndarray, t: float) -> None:
        """Every tracked person of one analysed frame: who turns out to be a suspect is known only later."""
        height, width = frame.shape[:2]
        boxes = np.clip(boxes, 0, [width, height] * 2).astype(int)
        for i, (track, box) in enumerate(zip(tracks, boxes)):
            track, (x1, y1, x2, y2) = int(track), box
            if x2 <= x1 or y2 <= y1:
                continue
            self.seen[track] = t
            area = float((x2 - x1) * (y2 - y1))
            if area > self.bodies.get(track, (0.0,))[0]:
                self.bodies[track] = (area, frame[y1:y2, x1:x2].copy())
            top = frame[y1 : y1 + max((y2 - y1) // 2, 1), x1:x2]  # top half holds the face
            row = find_face(self.detector, top)
            if row is None:
                continue
            x, y, w, h = row[0] + x1, row[1] + y1, row[2], row[3]
            # Never show a bystander's face: one that also lies in somebody else's box could be theirs.
            if any(inside(x + w / 2, y + h / 2, other) for j, other in enumerate(boxes) if j != i):
                continue
            side = max(w, h) * 0.8  # the face with some hair and chin round it
            left, up = int(max(x + w / 2 - side, 0)), int(max(y + h / 2 - side, 0))
            crop = frame[up : int(y + h / 2 + side), left : int(x + w / 2 + side)].copy()
            self.keep(track, float(min(w, h) * frontal(row)), t, crop)
        if t - self.cleaned >= CLEAN_EVERY_S:  # by the clock, not on save: a shop with no thefts keeps the promise too
            self.cleaned = t
            self.clean()
        for track in [k for k, at in self.seen.items() if t - at > FORGET_S]:
            for kept in (self.seen, self.faces, self.bodies):
                kept.pop(track, None)

    def keep(self, track: int, score: float, t: float, crop: np.ndarray) -> None:
        kept = self.faces.get(track, [])
        near = [f for f in kept if abs(f[1] - t) < GAP_S]
        if any(f[0] >= score for f in near):
            return
        kept = [f for f in kept if abs(f[1] - t) >= GAP_S] + [(score, t, crop)]
        self.faces[track] = sorted(kept, key=lambda f: -f[0])[:KEEP]

    def clean(self) -> None:
        for old in self.folder.glob("*.jpg"):
            try:
                if time.time() - old.stat().st_mtime > KEEP_DAYS * 86400:
                    old.unlink()
            except OSError:  # another camera's process deleted it first
                pass

    def save(self, track: int) -> dict:
        """Writes the pictures to the folder; {"photo": file name, "face": clear face or not} for the theft's log line."""
        jpg, has_face = self.photo(track)
        if not jpg:
            return {}
        name = f"ch{self.camera}-{time.strftime('%Y%m%d-%H%M%S')}-{track}-{'face' if has_face else 'body'}.jpg"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_bytes(jpg)
        except OSError as err:  # a full disk must not stop the theft watch
            print(f"suspect picture not saved ({type(err).__name__})", file=sys.stderr)
            return {}
        return {"photo": name, "face": has_face}

    def photo(self, track: int) -> tuple[bytes, bool]:
        """(JPEG, True) with the best faces side by side, (JPEG, False) of the whole person, or (b"", False)."""
        found = self.faces.get(track)
        if found:
            picture = np.hstack([tile(crop) for _, _, crop in found])
        elif track in self.bodies:
            picture = self.bodies[track][1]
            scale = BODY_MAX_PX / max(picture.shape[:2])
            if scale < 1:
                picture = cv2.resize(picture, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        else:
            return b"", False
        ok, jpg = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 92])
        return (jpg.tobytes() if ok else b""), bool(found)


def tile(crop: np.ndarray) -> np.ndarray:
    """The crop fitted into a TILE_PX square, its shape kept."""
    height, width = crop.shape[:2]
    scale = TILE_PX / max(height, width)
    size = (max(round(width * scale), 1), max(round(height * scale), 1))
    out = np.zeros((TILE_PX, TILE_PX, 3), np.uint8)
    out[: size[1], : size[0]] = cv2.resize(crop, size, interpolation=cv2.INTER_LANCZOS4 if scale > 1 else cv2.INTER_AREA)
    return out
