"""Person labels for the detect.py --show window: «Хэвийн» / «Сэжигтэй» like the browser demo.

OpenCV's built-in font has no Cyrillic, so the labels are drawn with a system font through supervision's
RichLabelAnnotator (Pillow). With no such font on the machine the labels fall back to plain ASCII.
"""

from pathlib import Path

import supervision as sv

FONTS = ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",  # Windows
         "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial Unicode.ttf",  # macOS
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf")  # Linux
PALETTE = sv.ColorPalette([sv.Color(22, 163, 74), sv.Color(220, 38, 38)])  # 0 = normal (green), 1 = suspicious (red)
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


def annotators() -> tuple[sv.BoxAnnotator, sv.LabelAnnotator | sv.RichLabelAnnotator, bool]:
    """(boxes, labels, True when the labels can show Cyrillic). Colours follow PALETTE through custom_color_lookup."""
    font = find_font()
    if font:
        return sv.BoxAnnotator(color=PALETTE), sv.RichLabelAnnotator(color=PALETTE, font_path=font, font_size=18), True
    return sv.BoxAnnotator(color=PALETTE), sv.LabelAnnotator(color=PALETTE), False
