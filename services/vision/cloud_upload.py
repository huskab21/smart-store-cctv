"""Training data to Supabase Storage: each shelf check's picture plus a JSON of what the check read.

supabase.txt next to shelf.py turns it on (missing file = off, nothing leaves the PC):
    line 1  project URL, e.g. https://abcdefgh.supabase.co
    line 2  publishable (or legacy anon) key; never the secret / service_role key on a shop PC
    line 3  optional: shop name used as the folder (default: this PC's name)
    line 4  optional: bucket (default: shelf-snapshots)

Files go to <bucket>/<shop>/<YYYY-MM-DD>/<HHMMSS>.jpg and .json. The bucket is private; its policy lets this key
only add files (see docs/supabase-setup.md), so a stolen key can neither read nor delete the pictures.
An upload that fails (no internet) waits in upload_queue/ and goes with a later check; the queue keeps the newest
QUEUE_MAX pairs, so a long outage cannot fill the disk.
"""

import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent
CONFIG = APP / "supabase.txt"
QUEUE = APP / "upload_queue"
QUEUE_MAX = 300  # pairs (~60 KB each): ~2 days of 10-min checks
DEFAULT_BUCKET = "shelf-snapshots"
_lock = threading.Lock()  # one upload run at a time; a slow one must not pile up threads


def load_config(path: Path = CONFIG) -> dict | None:
    """{'url', 'key', 'shop', 'bucket'}, or None when the file is missing or has no URL and key."""
    if not path.exists():
        return None
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8-sig").splitlines()]
    lines += [""] * (4 - len(lines))
    url, key, shop, bucket = lines[:4]
    if not url.startswith("https://") or not key:
        return None
    return {"url": url.rstrip("/"), "key": key, "shop": safe(shop or socket.gethostname()),
            "bucket": bucket or DEFAULT_BUCKET}


def safe(name: str) -> str:
    """A storage path segment: letters, digits, - and _ only (Cyrillic shop names become _)."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "shop"


def object_url(cfg: dict, path: str) -> str:
    return f"{cfg['url']}/storage/v1/object/{cfg['bucket']}/{urllib.parse.quote(path)}"


def put(cfg: dict, path: str, body: bytes, kind: str) -> None:
    """One file to Storage; raises on any failure. 409 (already there, e.g. a retry after a lost reply) is fine."""
    req = urllib.request.Request(object_url(cfg, path), body, method="POST", headers={
        "Authorization": f"Bearer {cfg['key']}", "apikey": cfg["key"], "Content-Type": kind, "x-upsert": "false"})
    try:
        urllib.request.urlopen(req, timeout=60).close()
    except urllib.error.HTTPError as err:
        # Storage answers 400 with the real code in the body, e.g. NoSuchBucket, Duplicate, row-level security.
        err.body = err.read()[:400]
        if err.code != 409 and b"Duplicate" not in err.body:
            raise


def queue_pair(name: str, jpg: bytes, meta: dict) -> None:
    """Keeps a pair for a later try; drops the oldest beyond QUEUE_MAX."""
    QUEUE.mkdir(exist_ok=True)
    (QUEUE / f"{name}.jpg").write_bytes(jpg)
    (QUEUE / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    pending = sorted(QUEUE.glob("*.json"))
    for old in pending[:-QUEUE_MAX]:
        old.unlink(missing_ok=True)
        old.with_suffix(".jpg").unlink(missing_ok=True)


def send_queue(cfg: dict) -> int:
    """Uploads queued pairs oldest first; stops at the first failure (still offline). Returns how many went."""
    sent = 0
    for meta_file in sorted(QUEUE.glob("*.json")) if QUEUE.exists() else []:
        jpg_file = meta_file.with_suffix(".jpg")
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        base = meta["path"]
        if jpg_file.exists():
            put(cfg, base + ".jpg", jpg_file.read_bytes(), "image/jpeg")
        put(cfg, base + ".json", json.dumps(meta, ensure_ascii=False, indent=1).encode(), "application/json")
        jpg_file.unlink(missing_ok=True)
        meta_file.unlink(missing_ok=True)
        sent += 1
    return sent


def _run(cfg: dict) -> None:
    if not _lock.acquire(blocking=False):
        return  # the previous run is still uploading; this pair is queued and goes next time
    try:
        send_queue(cfg)
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        code = getattr(err, "code", "")
        hint = " (check the bucket policy in docs/supabase-setup.md)" if code in (401, 403) else ""
        print(f"Supabase: upload failed, kept in upload_queue ({type(err).__name__} {code}){hint}", file=sys.stderr)
    finally:
        _lock.release()


def upload_check(jpg: bytes, meta: dict, cfg: dict | None = None) -> bool:
    """Queues one check (picture + what it read) and uploads in the background. False when Supabase is off."""
    cfg = cfg or load_config()
    if cfg is None or not jpg:
        return False
    now = time.localtime()
    name = time.strftime("%Y%m%d-%H%M%S", now)
    meta = {**meta, "shop": cfg["shop"], "taken_at": time.strftime("%Y-%m-%dT%H:%M:%S%z", now),
            "path": f"{cfg['shop']}/{time.strftime('%Y-%m-%d', now)}/{time.strftime('%H%M%S', now)}"}
    queue_pair(name, jpg, meta)
    threading.Thread(target=_run, args=(cfg,)).start()  # not a daemon: a --once run waits for it
    return True


if __name__ == "__main__":
    # python cloud_upload.py : one test file to check the URL, key and bucket policy.
    cfg = load_config()
    if cfg is None:
        sys.exit(f"Supabase is off: write the URL and key in {CONFIG} (line 1 URL, line 2 key)")
    try:
        put(cfg, f"{cfg['shop']}/_test/{int(time.time())}.json", b'{"test": true}', "application/json")
    except (urllib.error.URLError, TimeoutError) as err:
        detail = getattr(err, "body", b"").decode(errors="replace")
        sys.exit(f"upload FAILED: {getattr(err, 'code', '')} {err} {detail}")
    print(f"upload OK: {cfg['url']} bucket {cfg['bucket']} folder {cfg['shop']}/")
