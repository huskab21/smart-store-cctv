"""Person labels for the detect.py --show window: «Хэвийн» / «Сэжигтэй» like the browser demo.

OpenCV's built-in font has no Cyrillic, so the labels are drawn with a system font through Pillow.
With no such font on the machine the labels fall back to plain ASCII.
"""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONTS = ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",  # Windows
         "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial Unicode.ttf",  # macOS
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf")  # Linux
COLOURS = ((22, 163, 74), (220, 38, 38))  # RGB: 0 = normal (green), 1 = suspicious (red)
FLAG_S = 5.0  # a person stays «Сэжигтэй» this long after an alert, like the demo's badge


def find_font() -> str | None:
    return next((font for font in FONTS if Path(font).exists()), None)


def person_label(track: int, suspicious: bool, prob: float | None, cyrillic: bool = True) -> str:
    """«#3 Сэжигтэй · AI 87%»: the track id, the verdict and, with a model, its chance of "not normal"."""
    words = ("Сэжигтэй", "Хэвийн") if cyrillic else ("SUSPICIOUS", "normal")
    text = f"#{track} {words[0] if suspicious else words[1]}"
    if prob is None:
        return text
    return f"{text} · AI {prob:.0%}" if cyrillic else f"{text} AI {prob:.0%}"


@lru_cache(maxsize=256)
def tag(text: str, colour: int) -> np.ndarray:
    """One label as a small BGR picture, drawn once and kept: the same few texts come back on every picture."""
    path = find_font()
    font = ImageFont.truetype(path, 18) if path else ImageFont.load_default()
    box = font.getbbox(text)
    picture = Image.new("RGB", (box[2] + 12, box[3] + 8), COLOURS[colour])
    ImageDraw.Draw(picture).text((6, 2), text, font=font, fill="white")
    return np.ascontiguousarray(np.asarray(picture)[:, :, ::-1])


def draw_people(view: np.ndarray, boxes: np.ndarray, colours, texts: list[str]) -> np.ndarray:
    """Boxes with their labels above, onto view (BGR). colours: 0 or 1 per box, see COLOURS.

    Plain OpenCV and pasted tags: supervision's RichLabelAnnotator turns the whole picture into a Pillow image and
    back for every call, which at 20 pictures a second was over half of detect.py's time on a live camera.
    """
    for (x1, y1, x2, y2), colour, text in zip(boxes.astype(int).tolist(), colours, texts):
        cv2.rectangle(view, (x1, y1), (x2, y2), COLOURS[int(colour)][::-1], 2)
        patch = tag(text, int(colour))
        x, y = max(0, min(x1, view.shape[1] - patch.shape[1])), max(0, y1 - patch.shape[0])
        part = patch[:view.shape[0] - y, :view.shape[1] - x]
        view[y:y + part.shape[0], x:x + part.shape[1]] = part
    return view


# MediaPipe slots both pose models fill: shoulders, arms, hips, legs; wrists (15, 16) are drawn red.
LIMBS = ((11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24), (23, 25), (25, 27), (24, 26), (26, 28))
SEEN = 0.5  # the visibility rules.py counts as "there"


def draw_points(view: np.ndarray, poses: list) -> np.ndarray:
    """detect.py --points: each person's pose (33 x, y, visibility in 0..1 of the frame, or None) onto view (BGR)."""
    height, width = view.shape[:2]
    for pose in poses:
        if pose is None:
            continue
        at = {i: (int(x * width), int(y * height)) for i, (x, y, v) in enumerate(pose) if v >= SEEN}
        for a, b in LIMBS:
            if a in at and b in at:
                cv2.line(view, at[a], at[b], (235, 180, 40), 2)
        for i, point in at.items():
            cv2.circle(view, point, 5 if i in (15, 16) else 3, (38, 38, 220) if i in (15, 16) else (235, 180, 40), -1)
    return view
