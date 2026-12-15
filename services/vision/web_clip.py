"""Re-encode clips so a browser can play them with the demo's «Видео файл» button.

The public MNNIT clips are MPEG-4 Part 2 inside .mp4: detect.py and train.py read them, Chrome and Edge do not
("Видеог нээж чадсангүй"). This writes <name>.webm (VP8, no sound) next to each clip, or into --out.

  .venv/bin/python web_clip.py ../../data/public/mnnit-shoplifting/clips/theft-005.mp4
"""

import argparse
import sys
from pathlib import Path

import cv2


def convert(clip: Path, out: Path) -> int:
    """Returns the number of frames written; 0 when the clip cannot be read or VP8 cannot be written here."""
    video = cv2.VideoCapture(str(clip))
    size = int(video.get(cv2.CAP_PROP_FRAME_WIDTH)), int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"VP80"), video.get(cv2.CAP_PROP_FPS) or 25, size)
    frames = 0
    while writer.isOpened():
        ok, frame = video.read()
        if not ok:
            break
        writer.write(frame)
        frames += 1
    writer.release()
    video.release()
    if not frames:
        out.unlink(missing_ok=True)
    return frames


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clips", type=Path, nargs="+")
    ap.add_argument("--out", type=Path, help="folder for the .webm files (default: next to each clip)")
    args = ap.parse_args()
    failed = 0
    for clip in args.clips:
        out = (args.out or clip.parent) / f"{clip.stem}.webm"
        out.parent.mkdir(parents=True, exist_ok=True)
        frames = convert(clip, out)
        print(f"{out}: {frames} frames" if frames else f"could not convert {clip}", file=sys.stdout if frames else sys.stderr)
        failed += not frames
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
