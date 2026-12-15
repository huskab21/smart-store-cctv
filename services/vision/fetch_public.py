"""Download the public MNNIT shoplifting clips into data/public/mnnit-shoplifting/clips/.

Source: "Shoplifting Dataset (2022) - CV Laboratory MNNIT Allahabad", Mendeley Data,
doi:10.17632/r3yjf35hzr.2, licence CC BY 4.0 (see docs/licenses.md). 90 Normal and 92 Shoplifting clips,
640x480, 30 fps. Mendeley's own download sits behind a browser check, so this reads a public Hugging Face
copy at one pinned commit and checks every file's sha256 against that commit's listing. Files that are
already there with the right hash are skipped, so it is safe to run again.

    python fetch_public.py                      # everything, about 760 MB
    python fetch_public.py --only normal

It also adds one whole-clip `normal` row per Normal clip to labels.csv next to clips/ (train.py reads it). The
Shoplifting clips need hand-made rows: when the theft starts and ends in each clip.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = "menezes-luis/tcc-shoplifting"
REVISION = "35a46760b2a03a7e9325dc55ae39d8b974c64e64"  # pinned: a later push to the mirror cannot change what we get
FOLDERS = {"normal": "Shoplifting - MNNIT/Normal", "theft": "Shoplifting - MNNIT/Shoplifting"}
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "data" / "public" / "mnnit-shoplifting" / "clips"
AGENT = {"User-Agent": "dataset-fetch/1.0"}


def _get(url: str, timeout: float = 60):
    return urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=timeout)


def listing(kind: str) -> list[dict]:
    """[{name, path, size, sha256}] for one class, named like our own clips: normal-001.mp4, theft-001.mp4."""
    folder = urllib.parse.quote(FOLDERS[kind])
    with _get(f"https://huggingface.co/api/datasets/{REPO}/tree/{REVISION}/{folder}") as reply:
        entries = json.load(reply)
    files = []
    for entry in entries:
        number = re.search(r"\((\d+)\)\.mp4$", entry["path"])
        if entry.get("type") != "file" or not number or "lfs" not in entry:
            continue
        files.append({"name": f"{kind}-{int(number.group(1)):03d}.mp4", "path": entry["path"],
                      "size": entry["size"], "sha256": entry["lfs"]["oid"]})
    return sorted(files, key=lambda f: f["name"])


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(item: dict, out: Path) -> str:
    """Download one clip. Returns "have", "ok" or an error text; a wrong hash never stays on disk."""
    target = out / item["name"]
    if target.exists() and target.stat().st_size == item["size"] and sha256_of(target) == item["sha256"]:
        return "have"
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{urllib.parse.quote(item['path'])}"
    part = target.with_suffix(".part")
    try:
        with _get(url, timeout=120) as reply, part.open("wb") as handle:
            for block in iter(lambda: reply.read(1 << 20), b""):
                handle.write(block)
        if sha256_of(part) != item["sha256"]:
            part.unlink()
            return "hash mismatch"
        part.replace(target)
        return "ok"
    except OSError as error:  # URLError and timeouts are OSError
        part.unlink(missing_ok=True)
        return f"failed: {error}"


def add_normal_labels(out: Path) -> int:
    """One `normal` row over the whole clip for each Normal clip that has no row yet. Returns rows added."""
    import cv2  # only here: downloading alone needs no OpenCV

    labels = out.parent / "labels.csv"
    known = set()
    if labels.exists():
        with labels.open(newline="", encoding="utf-8-sig") as handle:
            known = {row["file"] for row in csv.DictReader(handle)}
    rows = []
    for clip in sorted(out.glob("normal-*.mp4")):
        if clip.name in known:
            continue
        video = cv2.VideoCapture(str(clip))
        fps, frames = video.get(cv2.CAP_PROP_FPS), video.get(cv2.CAP_PROP_FRAME_COUNT)
        video.release()
        if fps > 0 and frames > 0:
            rows.append([clip.name, "0.00", f"{frames / fps:.2f}", "normal", "MNNIT Normal class"])
    with labels.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        if not known and labels.stat().st_size == 0:
            writer.writerow(["file", "start_s", "end_s", "label", "note"])
        writer.writerows(rows)
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--only", choices=sorted(FOLDERS), help="one class only")
    parser.add_argument("--jobs", type=int, default=4, help="downloads at once")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    items = [item for kind in ([args.only] if args.only else sorted(FOLDERS)) for item in listing(kind)]
    print(f"{len(items)} clips, {sum(i['size'] for i in items) / 1e6:.0f} MB -> {args.out}", flush=True)

    counts: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for item, result in zip(items, pool.map(lambda i: fetch(i, args.out), items)):
            key = result if result in ("have", "ok") else "bad"
            counts[key] = counts.get(key, 0) + 1
            if key == "bad":
                print(f"  {item['name']}: {result}", flush=True)
            elif sum(counts.values()) % 20 == 0:
                print(f"  {sum(counts.values())}/{len(items)}", flush=True)
    print(f"downloaded {counts.get('ok', 0)}, already there {counts.get('have', 0)}, bad {counts.get('bad', 0)}")
    try:
        print(f"labels.csv: added {add_normal_labels(args.out)} normal rows")
    except ImportError:
        print("labels.csv not written: OpenCV is missing (pip install -r requirements-train.txt)")
    return 1 if counts.get("bad") else 0


if __name__ == "__main__":
    sys.exit(main())
