"""Opens the brush for the shelf zone of each camera in cameras.txt, one window after another (pick_zone.py).

    python draw_zones.py          # only cameras with no zone yet
    python draw_zones.py --all    # every camera again
    python draw_zones.py 5 7      # these cameras again

Esc skips a camera. multi_cam.py starts a camera within 30 s of its zone being saved.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from multi_cam import APP, ZONES, channel_url, read_channels


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("channels", nargs="*", type=int, help="cameras to (re)draw; default: those with no zone")
    ap.add_argument("--all", action="store_true", help="redraw every camera in cameras.txt")
    args = ap.parse_args()
    base = (APP / "camera.txt").read_text(encoding="utf-8").strip()
    ZONES.mkdir(exist_ok=True)
    channels = args.channels or [c for c in read_channels(APP / "cameras.txt")
                                 if args.all or not (ZONES / f"ch{c}.json").exists()]
    if not channels:
        print("every camera has a zone (use --all or name cameras to redraw)")
    for ch in channels:
        print(f"camera {ch}: paint over the shelves (left = paint, right = erase), Enter = save, Esc = skip", flush=True)
        out = ZONES / f"ch{ch}.json"
        tmp = out.with_suffix(".new")
        done = subprocess.run([sys.executable, str(APP / "pick_zone.py"), channel_url(base, ch), str(tmp)], cwd=APP)
        if done.returncode == 0 and tmp.exists():
            tmp.replace(out)  # one rename: multi_cam.py never reads a half-written file
            print(f"camera {ch}: saved {out.name}")
        else:
            tmp.unlink(missing_ok=True)
            print(f"camera {ch}: skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
