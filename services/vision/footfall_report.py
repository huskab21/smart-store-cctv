"""Print people counts for a time span from footfall_run.py's files.

    python footfall_report.py --from "2026-12-23 10:00" --to "2026-12-23 14:00" --by hour
    python footfall_report.py --from 2026-12-01 --to 2027-01-01 --by day
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from footfall import BUCKETS, read_crossings, read_now, summarize, totals
from footfall_page import split

APP = Path(__file__).parent


def report_text(rows: list[dict], by: str, cameras_now: list[dict]) -> str:
    head = totals(rows)
    lines = [
        "Одоо камерт харагдаж байна: " + (", ".join(
            f"{c['cam']} {c['visible']} ({split(c.get('male', 0), c.get('female', 0), c.get('unknown', 0))})"
            if c["fresh"] else f"{c['cam']} —" for c in cameras_now) or "мэдээлэлгүй"),
        f"Камерын доогуур өнгөрсөн: {head['passed']}  "
        f"({split(head['passed_male'], head['passed_female'], head['passed_unknown'])})",
        f"Дэлгүүрт орсон (үүдний камер): {head['entered']}  ({split(head['male'], head['female'], head['unknown'])})",
        f"Давхрын шугам давсан (орох + гарах): {head['floor_crossings']}",
        "",
        f"{'хугацаа':<17}{'камер':<10}{'төрөл':<10}{'орсон':>7}{'гарсан':>8}{'өнгөрсөн':>10}{'эрэгтэй':>9}{'эмэгтэй':>9}{'тодорхойгүй':>13}",
    ]
    for cell in summarize(rows, by):
        lines.append(f"{cell['bucket']:<17}{cell['cam']:<10}{cell['role']:<10}{cell['in']:>7}{cell['out']:>8}{cell['passed']:>10}"
                     f"{cell['male']:>9}{cell['female']:>9}{cell['unknown']:>13}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--folder", type=Path, default=APP / "footfall")
    ap.add_argument("--from", dest="start", required=True, type=datetime.fromisoformat, help='e.g. "2026-12-23 10:00"')
    ap.add_argument("--to", dest="end", required=True, type=datetime.fromisoformat, help="end, not included")
    ap.add_argument("--by", choices=tuple(BUCKETS), default="hour")
    args = ap.parse_args()
    if args.end <= args.start:
        print("--to must be after --from", file=sys.stderr)
        return 1
    print(report_text(read_crossings(args.folder, args.start, args.end), args.by, read_now(args.folder)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
