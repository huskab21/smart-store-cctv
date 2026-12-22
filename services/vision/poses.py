"""Pose of one person's box: MediaPipe Pose Landmarker lite (Apache-2.0, the browser demo's model) or RTMPose-m.

RtmPoseFinder (detect.py --pose rtm, the default): RTMPose-m from OpenMMLab (code Apache-2.0; the weights learnt from
Body7, which includes the non-commercial AI Challenger and MPII sets, so licence unsettled) run on OpenVINO, no new
library. On 4 shop clips with the same RF-DETR boxes it found a pose in 90-99% of boxes against 20-66% for MediaPipe.
It gives 17 COCO points; they are put in MediaPipe's 33 slots so action_features.py and rules.py work unchanged.
"""

from pathlib import Path
from urllib.request import urlopen, urlretrieve

import io
import zipfile

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
import openvino as ov

POSE_MODEL = Path(__file__).parent / "models" / "pose_landmarker_lite.task"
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


RTM_MODEL = Path(__file__).parent / "models" / "rtmpose-m.onnx"
RTM_URL = ("https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/"
           "rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.zip")
RTM_SIZE = (192, 256)  # model input width, height
RTM_PADDING = 1.25  # box grown by this much, as in the model's pipeline.json
RTM_MEAN, RTM_STD = np.array([123.675, 116.28, 103.53]), np.array([58.395, 57.12, 57.375])  # RGB
RTM_SIMCC_SPLIT = 2.0  # SimCC bins per input pixel
RTM_SCORE_BAR = 0.3  # RTMPose's usual "this joint is there"; scaled to MediaPipe's 0.5 visibility bar below
# COCO 17 -> MediaPipe 33: nose, eyes, ears, shoulders, elbows, wrists, hips, knees, ankles
COCO_TO_MP = (0, 2, 5, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)


def download_rtm_model() -> Path:
    if not RTM_MODEL.exists():
        RTM_MODEL.parent.mkdir(exist_ok=True)
        with urlopen(RTM_URL, timeout=120) as reply, zipfile.ZipFile(io.BytesIO(reply.read())) as archive:
            name = next(n for n in archive.namelist() if n.endswith("end2end.onnx"))
            RTM_MODEL.write_bytes(archive.read(name))
    return RTM_MODEL


def rtm_crop(box: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Centre and size (px) of the area the model sees: the box grown by RTM_PADDING, widened to 192:256."""
    x1, y1, x2, y2 = box
    center = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
    w, h = (x2 - x1) * RTM_PADDING, (y2 - y1) * RTM_PADDING
    aspect = RTM_SIZE[0] / RTM_SIZE[1]
    return center, np.array([w, w / aspect] if w > h * aspect else [h * aspect, h])


def rtm_decode(simcc_x: np.ndarray, simcc_y: np.ndarray, center: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """SimCC outputs (17, bins) -> (17, 3) of x px, y px, score (mean of the two axes' peaks)."""
    locs = np.stack([simcc_x.argmax(1), simcc_y.argmax(1)], 1) / RTM_SIMCC_SPLIT
    points = locs / np.array(RTM_SIZE) * scale + center - scale / 2
    return np.c_[points, (simcc_x.max(1) + simcc_y.max(1)) / 2]


def coco_to_pose(points: np.ndarray, width: int, height: int) -> list[tuple[float, float, float]]:
    """(17, 3) px + score -> MediaPipe's 33 (x, y, visibility) in 0..1 of the frame; points COCO lacks are NaN, 0.
    Visibility = score / (2 * RTM_SCORE_BAR), so RTMPose's bar lands on the 0.5 that rules.py and the features use."""
    pose = [(np.nan, np.nan, 0.0)] * 33
    for (x, y, score), slot in zip(points, COCO_TO_MP):
        pose[slot] = (float(x / width), float(y / height), float(min(1.0, score / (2 * RTM_SCORE_BAR))))
    return pose


class RtmPoseFinder:
    """Same find() as PoseFinder, with RTMPose-m on OpenVINO."""

    def __init__(self, threads: int = 2):
        config = {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_NUM_THREADS": threads}
        self.model = ov.Core().compile_model(str(download_rtm_model()), "CPU", config)

    def find(self, frame: np.ndarray, box: np.ndarray) -> list[tuple[float, float, float]] | None:
        height, width = frame.shape[:2]
        if box[2] - box[0] < MIN_SIDE / 2 or box[3] - box[1] < MIN_SIDE / 2:
            return None
        center, scale = rtm_crop(box)
        corner = center - scale / 2
        warp = np.array([[RTM_SIZE[0] / scale[0], 0, -corner[0] * RTM_SIZE[0] / scale[0]],
                         [0, RTM_SIZE[1] / scale[1], -corner[1] * RTM_SIZE[1] / scale[1]]])
        crop = cv2.warpAffine(frame, warp, RTM_SIZE, flags=cv2.INTER_LINEAR)
        image = (cv2.cvtColor(crop, cv2.COLOR_BGR2RGB) - RTM_MEAN) / RTM_STD  # the export expects RGB
        simcc_x, simcc_y = self.model(image.transpose(2, 0, 1)[None].astype(np.float32)).to_tuple()
        return coco_to_pose(rtm_decode(simcc_x[0], simcc_y[0], center, scale), width, height)
