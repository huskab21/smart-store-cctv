"""Keeps the shop PC up to date: new code and a newly trained model come from the project's latest GitHub release.

The team publishes one with make_update.py and `gh release create` (see make_update.py). windows/run.bat starts this
once at login with --every 1800: when the latest release is not the one installed, its vision-update.zip is checked
against its .sha256, the files are replaced (the old ones go to backup/<old version>/) and detect.py is stopped, so
run.bat starts it again on the new version. This shop's own files (camera.txt, zone.json, telegram.txt, rate.txt,
logs/, .venv/) are never touched. Progress goes to logs/update.log. update_url.txt (one line) overrides the release URL.
"""

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import psutil

APP = Path(__file__).resolve().parent
LATEST = "https://api.github.com/repos/huskab21/smart-store-cctv/releases/latest"
ASSET = "vision-update.zip"
KEEP = {"camera.txt", "zone.json", "telegram.txt", "rate.txt", "version.txt", "update_url.txt"}
KEEP_DIRS = {".venv", "logs", "backup"}
# shortcut: cmd reads a .bat while it runs it, so the running run.bat is never replaced; a new run.bat needs the installer.
SKIP = {"windows/run.bat"}


def log(text: str) -> None:
    (APP / "logs").mkdir(exist_ok=True)
    with open(APP / "logs" / "update.log", "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


def get(url: str, timeout: float = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "smart-store-vision-updater", "Accept": "application/vnd.github+json, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def latest_release(url: str) -> tuple[str, dict[str, str]]:
    """(tag, {asset name: download url}) of the latest release."""
    rel = json.loads(get(url))
    return rel["tag_name"], {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}


def check_zip(data: bytes, sha_text: str) -> zipfile.ZipFile:
    """The zip, if it matches its published sha256 and looks like this app; else ValueError."""
    if hashlib.sha256(data).hexdigest() != sha_text.split()[0].lower():
        raise ValueError("sha256 does not match: download broken or tampered with")
    z = zipfile.ZipFile(io.BytesIO(data))
    for name in z.namelist():
        if name.startswith(("/", "\\")) or ":" in name or ".." in name.replace("\\", "/").split("/"):
            raise ValueError(f"unsafe path in zip: {name}")
    if "detect.py" not in z.namelist():
        raise ValueError("not a vision update: no detect.py in the zip")
    return z


def wanted(name: str) -> bool:
    return not name.endswith("/") and name not in KEEP | SKIP and name.split("/")[0] not in KEEP_DIRS


def install_requirements(z: zipfile.ZipFile, app: Path) -> None:
    """New packages first: if pip fails, nothing of the update is applied and the old version keeps running."""
    if "requirements.txt" not in z.namelist():
        return
    new = z.read("requirements.txt")
    old = app / "requirements.txt"
    if old.exists() and old.read_bytes() == new:
        return
    tmp = app / "logs" / "requirements.update.txt"
    tmp.parent.mkdir(exist_ok=True)
    tmp.write_bytes(new)
    python = Path(sys.executable).with_name("python.exe") if os.name == "nt" else Path(sys.executable)  # not pythonw
    subprocess.run([str(python), "-m", "pip", "install", "-q", "-r", str(tmp)], check=True, capture_output=True)


def apply(z: zipfile.ZipFile, app: Path, tag: str, old: str) -> list[str]:
    """Replaces the app's files with the zip's; returns the names written."""
    install_requirements(z, app)
    names = [n for n in z.namelist() if wanted(n)]
    backup = app / "backup" / (old or "installer")
    for name in names:
        dest = app / name
        if dest.exists():
            (backup / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, backup / name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".new")
        tmp.write_bytes(z.read(name))
        os.replace(tmp, dest)  # a running detect.py keeps its old code until it restarts
    (app / "version.txt").write_text(tag, encoding="utf-8")
    return names


def stop_detector(app: Path, with_loop: bool = False) -> int:
    """Stops the background detect.py (not the «Камер харах» window); run.bat starts it again in 10 s.
    with_loop also stops run.bat itself, so it does not start detect.py again (show.bat, while it uses the webcam)."""
    run_bat = str(app / "windows" / "run.bat").lower()
    stopped = 0
    for p in psutil.process_iter(["cmdline", "cwd"]):
        try:
            cmd = p.info["cmdline"] or []
            if with_loop and run_bat in " ".join(cmd).lower().replace('"', ""):
                p.kill()  # first the loop, so it cannot restart the detector killed below
                stopped += 1
        except (psutil.Error, OSError):
            pass
    for p in psutil.process_iter(["cmdline", "cwd"]):
        try:
            cmd = p.info["cmdline"] or []
            if "detect.py" in cmd and "--show" not in cmd and Path(p.info["cwd"] or ".").resolve() == app:
                p.kill()
                stopped += 1
        except (psutil.Error, OSError):
            pass
    return stopped


def check_once(app: Path, url: str) -> bool:
    tag, assets = latest_release(url)
    version = app / "version.txt"
    old = version.read_text(encoding="utf-8").strip() if version.exists() else ""
    if tag == old:
        return False
    if ASSET not in assets or ASSET + ".sha256" not in assets:
        log(f"{tag}: the release has no {ASSET} + .sha256, skipped")
        return False
    z = check_zip(get(assets[ASSET], timeout=600), get(assets[ASSET + ".sha256"]).decode())
    names = apply(z, app, tag, old)
    log(f"updated {old or 'installer'} -> {tag}: {len(names)} files, restarted {stop_detector(app)} detector process(es)")
    return True


def lock(app: Path):
    """An OS lock held while this process lives: the open file, or None when another updater holds it."""
    (app / "logs").mkdir(exist_ok=True)
    f = open(app / "logs" / "updater.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--every", type=float, help="keep running and check every N seconds (default: check once)")
    args = ap.parse_args()
    held = lock(APP)  # one updater at a time, also against a --every loop started by run.bat
    if held is None:
        return 0
    url_file = APP / "update_url.txt"
    url = url_file.read_text(encoding="utf-8").strip() if url_file.exists() else LATEST
    while True:
        try:
            check_once(APP, url)
        except urllib.error.HTTPError as err:
            log(f"no update: {url} answered {err.code}" + (" (no release yet)" if err.code == 404 else ""))
        except (urllib.error.URLError, TimeoutError) as err:
            log(f"no update: offline ({err})")
        except subprocess.CalledProcessError as err:
            log(f"update not applied: pip failed: {err.stderr.decode(errors='replace')[-500:]}")
        except (ValueError, OSError, zipfile.BadZipFile, KeyError) as err:
            log(f"update not applied: {err}")
        if not args.every:
            return 0
        time.sleep(args.every)


if __name__ == "__main__":
    sys.exit(main())
