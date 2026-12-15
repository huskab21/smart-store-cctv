"""Team side (Mac, cloud or Windows): pack the shop app, and a newly trained model, into an update for updater.py.

    python train.py --data <shop clips>                               # on the Mac / cloud: writes data/models/actions.json
    python make_update.py --model ../../data/models/actions.json      # writes dist/vision-update.zip + .sha256
    gh release create vision-v1.1 dist/vision-update.zip dist/vision-update.zip.sha256 --notes "what changed"

Every shop PC that is on picks the release up within 30 minutes, keeps its own camera.txt and zone.json, and
restarts on the new version. Same files as windows/setup.iss, without the large detector model in models/ (it
rarely changes; reinstall for a new one). Without --model the shop keeps the action model it has.
"""

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

from updater import ASSET, SKIP

HERE = Path(__file__).resolve().parent


def app_files() -> list[tuple[Path, str]]:
    """(file, name in the zip): the code the installer ships."""
    files = [(p, p.name) for p in sorted(HERE.glob("*.py"))]
    files.append((HERE / "requirements.txt", "requirements.txt"))
    files.append((HERE / "shelf_setup.html", "shelf_setup.html"))
    files += [(p, f"windows/{p.name}") for p in sorted((HERE / "windows").iterdir()) if p.is_file()]
    return [(p, name) for p, name in files if name not in SKIP]


def build(out_dir: Path, model: Path | None) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / ASSET
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for path, name in app_files():
            z.write(path, name)
        if model:
            z.write(model, "models/actions.json")
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    (out_dir / (ASSET + ".sha256")).write_text(f"{digest}  {ASSET}\n", encoding="ascii")
    return zip_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", type=Path, help="action model from train.py to send to the shops (actions.json)")
    ap.add_argument("--out", type=Path, default=HERE / "dist")
    args = ap.parse_args()
    if args.model and not args.model.is_file():
        print(f"no model at {args.model}", file=sys.stderr)
        return 1
    path = build(args.out, args.model)
    print(f"wrote {path} and {path.name}.sha256: attach both to a GitHub release (see --help)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
