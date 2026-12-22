"""MediaPipe Pose Landmarker lite on one person's box (Apache-2.0, no torch). Same model as the browser demo."""

from pathlib import Path
from urllib.request import urlretrieve

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

import os

# POSE_MODEL=<path to pose_landmarker_full.task / _heavy.task> tries a more exact (slower) model; same 33 points.
POSE_MODEL = Path(os.environ.get("POSE_MODEL") or Path(__file__).parent / "models" / "pose_landmarker_lite.task")
POSE_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/"
            "pose_landmarker_lite.task")
MARGIN = 0.15  # widen the box: arms reaching out of the detector box still need to be in the crop
MIN_SIDE = 32  # px; smaller crops give no usable pose


def download_pose_model() -> Path:
    if not POSE_MODEL.exists():
        POSE_MODEL.parent.mkdir(exist_ok=True)
        urlretrieve(POSE_URL, POSE_MODEL)
    return POSE_MODEL


def crop_box(box: np.ndarray, width: int, height: int) -> tuple[int, int, int, int]:
    """Person box widened by MARGIN on each side, clipped to the frame."""
    x1, y1, x2, y2 = box
    mx, my = (x2 - x1) * MARGIN, (y2 - y1) * MARGIN
    return max(0, int(x1 - mx)), max(0, int(y1 - my)), min(width, int(x2 + mx)), min(height, int(y2 + my))


def to_frame(points: list[tuple[float, float, float]], crop: tuple[int, int, int, int], width: int,
             height: int) -> list[tuple[float, float, float]]:
    """Crop-normalised landmarks -> full-frame 0..1, so they match the shelf zone and rules.py."""
    x1, y1, x2, y2 = crop
    return [((x1 + x * (x2 - x1)) / width, (y1 + y * (y2 - y1)) / height, v) for x, y, v in points]


class PoseFinder:
    def __init__(self):
        options = vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(download_pose_model())),
                                               running_mode=vision.RunningMode.IMAGE, num_poses=1)
        self.landmarker = vision.PoseLandmarker.create_from_options(options)

    def find(self, frame: np.ndarray, box: np.ndarray) -> list[tuple[float, float, float]] | None:
        height, width = frame.shape[:2]
        crop = crop_box(box, width, height)
        x1, y1, x2, y2 = crop
        if x2 - x1 < MIN_SIDE or y2 - y1 < MIN_SIDE:
            return None
        rgb = cv2.cvtColor(np.ascontiguousarray(frame[y1:y2, x1:x2]), cv2.COLOR_BGR2RGB)
        found = self.landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).pose_landmarks
        if not found:
            return None
        return to_frame([(p.x, p.y, p.visibility or 0.0) for p in found[0]], crop, width, height)
