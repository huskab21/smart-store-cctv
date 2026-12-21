"""Cut the busiest minutes out of long DVR recordings as `normal` training clips.

    .venv/bin/python cut_busy.py ../../data/raw-mp4/*.mp4 --out ../../data/shop-normal --per-video 3

Reads each recording once at 1 frame a second (ffmpeg, scaled to 160x90), counts the seconds in which
`detector.MotionGate` saw movement, and cuts the `--length` second windows with the most moving seconds
(no overlap) to `<out>/clips/shop-NNN.mp4`, 1280 px wide H.264 without sound. Every clip gets one whole-clip
`normal` row in `<out>/labels.csv`, so `train.py --data <out>` reads it. Use it only on footage where nobody
stole anything: the rows say so. Motion is not a person (a door, the light), so a window may hold no one; such
a window just gives the trainer no poses.

Footage and clips stay under data/ (git ignores it): shop footage never goes to git or to outside services.
"""

import argparse
import csv
import subprocess
from pathlib import Path

import numpy as np

from detector import MotionGate

SIZE = (160, 90)  # what MotionGate looks at, so ffmpeg does the scaling


def best_windows(moved: list[bool], length: int, count: int) -> list[int]:
    """Start seconds of up to `count` windows of `length` seconds with the most moving seconds, no two overlapping."""
    if length <= 0 or len(moved) < length:
        return []
    sums = np.convolve(np.asarray(moved, dtype=int), np.ones(length, dtype=int), mode="valid")  # sums[t] = window at t
    taken = np.zeros(len(moved), dtype=bool)
    starts: list[int] = []
    for t in np.argsort(-sums, kind="stable"):
        if len(starts) == count or sums[t] == 0:
            break
        if not taken[t:t + length].any():
            starts.append(int(t))
            taken[max(0, t - length + 1):t + length] = True  # a start closer than `length` would overlap this one
    return sorted(starts)


def moving_seconds(video: Path) -> list[bool]:
    """One bool per second of the recording: did anything move."""
    command = ["ffmpeg", "-v", "error", "-hwaccel", "videotoolbox", "-i", str(video),
               "-vf", f"fps=1,scale={SIZE[0]}:{SIZE[1]}", "-an", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    frame_bytes = SIZE[0] * SIZE[1] * 3
    gate = MotionGate()
    moved: list[bool] = []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        while chunk := process.stdout.read(frame_bytes):
            if len(chunk) < frame_bytes:
                break
            moved.append(bool(gate.moved(np.frombuffer(chunk, np.uint8).reshape(SIZE[1], SIZE[0], 3))))
    return moved


def cut(video: Path, start: int, length: int, target: Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", str(video), "-t", str(length),
                    "-vf", "scale=1280:-2", "-an", "-c:v", "libx264", "-crf", "23", "-preset", "veryfast",
                    str(target)], check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("videos", type=Path, nargs="+")
    ap.add_argument("--out", type=Path, required=True, help="dataset folder: clips/ and labels.csv go here")
    ap.add_argument("--length", type=int, default=60, help="seconds per clip")
    ap.add_argument("--per-video", type=int, default=3, help="clips per recording")
    ap.add_argument("--min-moving", type=float, default=0.15, help="skip a window with a smaller share of moving seconds")
    args = ap.parse_args()

    clips = args.out / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    labels = args.out / "labels.csv"
    rows = list(csv.reader(labels.open())) if labels.exists() else [["file", "start_s", "end_s", "label", "note"]]
    number = len(rows)  # the header row stands for the clip numbered 0
    for video in sorted(args.videos):
        moved = moving_seconds(video)
        starts = [t for t in best_windows(moved, args.length, args.per_video)
                  if sum(moved[t:t + args.length]) >= args.min_moving * args.length]
        print(f"{video.name}: {len(moved)} s read, {sum(moved)} moving, {len(starts)} windows", flush=True)
        for start in starts:
            name = f"shop-{number:03d}.mp4"
            number += 1
            cut(video, start, args.length, clips / name)
            rows.append([name, "0", str(args.length), "normal", f"{video.stem} at {start} s, no theft (owner)"])
    with labels.open("w", newline="") as handle:
        csv.writer(handle).writerows(rows)
    print(f"{number - 1} clips in {clips}")


if __name__ == "__main__":
    main()
