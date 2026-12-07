"""Watchlist face matching on OpenVINO (Open Model Zoo models, no torch).

watchlist/ holds one or more photos per person, named <name>.jpg or <name>_2.jpg.
Each tracked person's face is compared to them; a close match is reported once per track.
"""

from pathlib import Path
from urllib.request import urlretrieve

import cv2
import numpy as np
import openvino as ov

MODELS_DIR = Path(__file__).parent / "models"
FACE_DETECTOR = "face-detection-retail-0004"  # input 300x300 BGR, output [1,1,200,7]
FACE_EMBEDDER = "face-reidentification-retail-0095"  # input 128x128 BGR, output 256 numbers
MODEL_URL = "https://storage.openvinotoolkit.org/repositories/open_model_zoo/2023.0/models_bin/1/{0}/FP32/{0}.{1}"
MIN_FACE_PX = 40  # smaller faces carry too little detail to match; skip them rather than guess
IMAGE_TYPES = {".jpg", ".jpeg", ".png"}


def download_models() -> None:
    for name in (FACE_DETECTOR, FACE_EMBEDDER):
        for ext in ("xml", "bin"):
            target = MODELS_DIR / f"{name}.{ext}"
            if not target.exists():
                urlretrieve(MODEL_URL.format(name, ext), target)


def _blob(image: np.ndarray, size: int) -> np.ndarray:
    return cv2.resize(image, (size, size)).transpose(2, 0, 1)[None].astype(np.float32)  # OMZ models take raw BGR


def find_face(detector, image: np.ndarray, conf: float = 0.9) -> np.ndarray | None:
    """Biggest confident face as a crop, or None.

    conf 0.9: on overhead shop footage 0.6 let in a sweater and 0.8 the back of a head (2026-12-07 sample clips).
    """
    height, width = image.shape[:2]
    rows = detector(_blob(image, 300))[0].reshape(-1, 7)  # image_id, label, conf, x1, y1, x2, y2 (0..1)
    rows = rows[rows[:, 2] >= conf]
    if not len(rows):
        return None
    x1, y1, x2, y2 = (rows[np.argmax((rows[:, 5] - rows[:, 3]) * (rows[:, 6] - rows[:, 4])), 3:7]
                      * [width, height, width, height]).astype(int)
    x1, y1 = max(x1, 0), max(y1, 0)
    if min(x2 - x1, y2 - y1) < MIN_FACE_PX:
        return None
    return image[y1:y2, x1:x2]


def embed(embedder, face: np.ndarray) -> np.ndarray:
    vector = embedder(_blob(face, 128))[0].reshape(-1)
    return vector / np.linalg.norm(vector)


class FaceWatch:
    def __init__(self, watchlist_dir: Path, threshold: float, device: str = "CPU"):
        download_models()
        core = ov.Core()
        self.detector = core.compile_model(str(MODELS_DIR / f"{FACE_DETECTOR}.xml"), device)
        self.embedder = core.compile_model(str(MODELS_DIR / f"{FACE_EMBEDDER}.xml"), device)
        self.threshold = threshold  # cosine similarity; tune on real shop footage
        self.names: list[str] = []
        vectors = []
        for photo in sorted(watchlist_dir.iterdir()):
            if photo.suffix.lower() not in IMAGE_TYPES:
                continue
            image = cv2.imread(str(photo))
            face = find_face(self.detector, image) if image is not None else None
            if face is None:
                raise ValueError(f"no clear face in {photo.name}")
            self.names.append(photo.stem.split("_")[0])
            vectors.append(embed(self.embedder, face))
        if not vectors:
            raise ValueError(f"no photos in {watchlist_dir}")
        self.vectors = np.stack(vectors)

    def match(self, person: np.ndarray) -> tuple[str, float] | None:
        """Best watchlist name for a person crop, or None when no face or no close match."""
        face = find_face(self.detector, person)
        if face is None:
            return None
        scores = self.vectors @ embed(self.embedder, face)
        best = int(np.argmax(scores))
        return (self.names[best], float(scores[best])) if scores[best] >= self.threshold else None
