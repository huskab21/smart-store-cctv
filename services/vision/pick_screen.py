"""Choose the part of the screen that shows the camera (for browser-only cameras, e.g. UniFi Stream Sharing).

  .venv\\Scripts\\python pick_screen.py            # saves screen.txt

A screenshot fills the screen: drag a box around the camera picture, then Enter (Esc / c = cancel).
screen.txt then holds e.g. screen:812,230,940,940 for detect.py and pick_zone.py:
  set /p CAMERA=<screen.txt
"""

import sys
from pathlib import Path

import cv2
import numpy as np

WIN = "pick_screen: drag a box around the camera, then Enter"


def main() -> int:
    import mss

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("screen.txt")
    with (mss.MSS() if hasattr(mss, "MSS") else mss.mss()) as sct:
        screen = sct.monitors[1]
        shot = cv2.cvtColor(np.asarray(sct.grab(screen)), cv2.COLOR_BGRA2BGR)
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    x, y, w, h = cv2.selectROI(WIN, shot, showCrosshair=False)
    cv2.destroyAllWindows()
    if w < 32 or h < 32:
        print("Nothing chosen (the box must be bigger). Run again.")
        return 1
    spec = f"screen:{screen['left'] + x},{screen['top'] + y},{w},{h}"
    out.write_text(spec + "\n", encoding="utf-8")
    print(f"saved {out}: {spec}")
    print("Do not move or resize the browser now: the box is fixed to these screen pixels.")
    if min(w, h) < 500 or not 0.75 < w / h < 1.33:
        print(f"!! The box is {w}x{h}. For a 360 camera box the WHOLE round picture (about square, 800+ px). Run again if needed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
