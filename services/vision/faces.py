"""Watchlist face matching with OpenCV's built-in YuNet + SFace (opencv_zoo, MIT / Apache-2.0, no torch).

watchlist/ holds one or more photos per person, named <name>.jpg or <name>_2.jpg.
Each tracked person's face is compared to them; a close match is reported once per track.
"""

from pathlib import Path
from urllib.request import urlretrieve

import cv2
import numpy as np

MODELS_DIR = Path(__file__).parent / "models"
ZOO_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/"
FACE_DETECTOR = "face_detection_yunet_2023mar.onnx"  # rows: x, y, w, h, 5 landmarks (x, y), score
FACE_EMBEDDER = "face_recognition_sface_2021dec.onnx"  # 128 numbers per aligned 112x112 face
MIN_FACE_PX = 40  # smaller faces carry too little detail to match; skip them rather than guess
IMAGE_TYPES = {".jpg", ".jpeg", ".png"}


def download_models() -> None:
    MODELS_DIR.mkdir(exist_ok=True)
    for folder, name in (("face_detection_yunet", FACE_DETECTOR), ("face_recognition_sface", FACE_EMBEDDER)):
        if not (MODELS_DIR / name).exists():
            urlretrieve(f"{ZOO_URL}{folder}/{name}", MODELS_DIR / name)


def load_models():
    download_models()
    detector = cv2.FaceDetectorYN.create(str(MODELS_DIR / FACE_DETECTOR), "", (320, 320), 0.5)
    return detector, cv2.FaceRecognizerSF.create(str(MODELS_DIR / FACE_EMBEDDER), "")


def find_face(detector, image: np.ndarray, conf: float = 0.8) -> np.ndarray | None:
    """Biggest confident face as a YuNet row (box, landmarks, score), or None.

    conf 0.8: YuNet scores angled overhead faces lower than the old OMZ detector; on the 3 sample clips every face
    >= 0.8 was real and 0.78 was the side of a bald head (2026-12-08).
    """
    detector.setInputSize((image.shape[1], image.shape[0]))
    _, rows = detector.detect(image)
    if rows is None:
        return None
    rows = rows[rows[:, -1] >= conf]
    if not len(rows):
        return None
    row = rows[np.argmax(rows[:, 2] * rows[:, 3])]
    return row if min(row[2], row[3]) >= MIN_FACE_PX else None


def embed(embedder, image: np.ndarray, face: np.ndarray) -> np.ndarray:
    vector = embedder.feature(embedder.alignCrop(image, face)).reshape(-1)
    return vector / np.linalg.norm(vector)


class FaceWatch:
    def __init__(self, watchlist_dir: Path, threshold: float):
        self.detector, self.embedder = load_models()
        self.threshold = threshold  # cosine similarity; SFace authors use 0.363, tune on shop footage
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
            vectors.append(embed(self.embedder, image, face))
        if not vectors:
            raise ValueError(f"no photos in {watchlist_dir}")
        self.vectors = np.stack(vectors)

    def match(self, person: np.ndarray) -> tuple[str, float] | None:
        """Best watchlist name for a person crop, or None when no face or no close match."""
        face = find_face(self.detector, person)
        if face is None:
            return None
        scores = self.vectors @ embed(self.embedder, person, face)
        best = int(np.argmax(scores))
        return (self.names[best], float(scores[best])) if scores[best] >= self.threshold else None
