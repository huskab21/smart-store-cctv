"""The owner's answer to each theft alert, «Зөв» or «Буруу дохио», pressed in camera_monitor.py.

verdicts.csv holds one row per press: at,cam,track,score,signals,verdict,judged_at. A changed mind adds a row and the
last one counts. No pictures and no names; it stays on the shop PC. at + cam find the moment for mark.py.
"""

import csv
import time
from pathlib import Path

FIELDS = ("at", "cam", "track", "score", "signals", "verdict", "judged_at")
TEXT = {"theft": "✔ Зөв", "false": "✘ Буруу дохио"}  # the keys are dashboard.py's too


def save(path: Path, cam: int, event: dict, verdict: str) -> None:
    with path.open("a", newline="", encoding="utf-8") as out:
        rows = csv.writer(out)
        if out.tell() == 0:
            rows.writerow(FIELDS)
        rows.writerow([event.get("at", ""), cam, event.get("track", ""), event.get("score", ""),
                       " ".join(event.get("signals", [])), verdict, time.strftime("%Y-%m-%d %H:%M:%S")])


def tally(path: Path) -> tuple[int, int]:
    """(alerts the owner called right, alerts answered)."""
    if not path.exists():
        return 0, 0
    with path.open(newline="", encoding="utf-8") as f:
        last = {(r["at"], r["cam"], r["track"]): r["verdict"] for r in csv.DictReader(f)}
    return sum(v == "theft" for v in last.values()), len(last)
