"""Team machine: downloads the daily hours (daily_hour.py) from Supabase to data/samples/shop/ and deletes them there.

    python fetch_hours.py            # every piece in the bucket
    python fetch_hours.py --keep     # download only, leave them in Supabase

Needs the project URL and the secret (service_role) key, in services/vision/.env.local (git-ignored):
    SUPABASE_URL=https://<ref>.supabase.co
    SUPABASE_SECRET_KEY=sb_secret_...
The secret key reads and deletes everything: only on a team machine, never on a shop PC or in git.
A piece is deleted only after its file is on disk at the size Supabase reports; files already there are skipped.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent
OUT = APP.parents[1] / "data" / "samples" / "shop"
BUCKET = "daily-hours"


def load_env(path: Path = APP / ".env.local") -> dict:
    """SUPABASE_URL and SUPABASE_SECRET_KEY from the environment, else from .env.local."""
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                env[key.strip()] = value.strip().strip('"')
    env.update({k: v for k, v in os.environ.items() if k.startswith("SUPABASE_")})
    return env


class Storage:
    def __init__(self, url: str, key: str, bucket: str = BUCKET):
        self.base, self.key, self.bucket = f"{url.rstrip('/')}/storage/v1", key, bucket

    def call(self, method: str, path: str, body: dict | None = None) -> bytes:
        req = urllib.request.Request(f"{self.base}/{path}", json.dumps(body).encode() if body is not None else None,
                                     method=method, headers={"Authorization": f"Bearer {self.key}", "apikey": self.key,
                                                             "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as reply:
            return reply.read()

    def files(self, prefix: str = "") -> list[tuple[str, int]]:
        """(path, size) of every file under prefix; folders are walked (Storage lists one level at a time)."""
        found = []
        entries = json.loads(self.call("POST", f"object/list/{self.bucket}", {"prefix": prefix, "limit": 1000, "offset": 0}))
        for entry in entries:
            path = f"{prefix}/{entry['name']}" if prefix else entry["name"]
            if entry.get("id") is None:  # a folder
                found += self.files(path)
            else:
                found.append((path, int((entry.get("metadata") or {}).get("size", -1))))
        return found

    def download(self, path: str) -> bytes:
        return self.call("GET", f"object/{self.bucket}/{urllib.parse.quote(path)}")

    def delete(self, paths: list[str]) -> None:
        self.call("DELETE", f"object/{self.bucket}", {"prefixes": paths})


def fetch(storage: Storage, out: Path, keep: bool) -> int:
    """Downloads every file to out/<shop>/<date>/<name>; deletes each one in Supabase once it is safely on disk."""
    got = 0
    for path, size in sorted(storage.files()):
        target = out / path
        if not (target.exists() and target.stat().st_size == size):
            data = storage.download(path)
            if size >= 0 and len(data) != size:
                print(f"{path}: got {len(data)} of {size} bytes, left in Supabase", file=sys.stderr)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            got += 1
            print(f"{path} ({len(data) / 1e6:.1f} MB)", flush=True)
        if not keep:
            storage.delete([path])
    return got


def main() -> int:
    ap = argparse.ArgumentParser(description="Download the daily hours from Supabase and delete them there.")
    ap.add_argument("--keep", action="store_true", help="do not delete in Supabase")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    env = load_env()
    if not env.get("SUPABASE_URL", "").startswith("https://") or not env.get("SUPABASE_SECRET_KEY"):
        print(f"write SUPABASE_URL and SUPABASE_SECRET_KEY in {APP / '.env.local'}", file=sys.stderr)
        return 1
    try:
        got = fetch(Storage(env["SUPABASE_URL"], env["SUPABASE_SECRET_KEY"]), args.out, args.keep)
    except urllib.error.HTTPError as err:
        print(f"Supabase said {err.code}: {err.read()[:300].decode(errors='replace')}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError) as err:
        print(f"cannot reach Supabase: {err}", file=sys.stderr)
        return 1
    print(f"{got} new files in {args.out}" + ("" if args.keep else ", deleted in Supabase"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
