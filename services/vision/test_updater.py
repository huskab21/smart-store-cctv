"""updater.py applies a release safely: checks the hash, never touches the shop's own files, backs up what it replaces."""

import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import make_update
from updater import apply, check_zip, lock


def zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest() + "  vision-update.zip\n"


class CheckZip(unittest.TestCase):
    def test_good_zip(self):
        data = zip_bytes({"detect.py": b"new"})
        self.assertEqual(check_zip(data, sha(data)).namelist(), ["detect.py"])

    def test_wrong_hash(self):
        data = zip_bytes({"detect.py": b"new"})
        with self.assertRaises(ValueError):
            check_zip(data, sha(b"other"))

    def test_path_outside_the_app(self):
        data = zip_bytes({"detect.py": b"x", "../evil.py": b"x"})
        with self.assertRaises(ValueError):
            check_zip(data, sha(data))

    def test_not_this_app(self):
        data = zip_bytes({"readme.txt": b"x"})
        with self.assertRaises(ValueError):
            check_zip(data, sha(data))


class Apply(unittest.TestCase):
    def test_replaces_code_keeps_shop_files_and_backs_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "detect.py").write_bytes(b"old")
            (app / "camera.txt").write_bytes(b"rtsp://shop")
            (app / "windows").mkdir()
            (app / "windows" / "run.bat").write_bytes(b"running")
            data = zip_bytes({
                "detect.py": b"new",
                "camera.txt": b"0",
                "zone.json": b"[]",
                "windows/run.bat": b"changed",
                "windows/show.bat": b"show",
                "models/actions.json": b"{}",
                ".venv/evil.py": b"x",
            })
            names = apply(check_zip(data, sha(data)), app, "vision-v2", "vision-v1")
            self.assertEqual(sorted(names), ["detect.py", "models/actions.json", "windows/show.bat"])
            self.assertEqual((app / "detect.py").read_bytes(), b"new")
            self.assertEqual((app / "camera.txt").read_bytes(), b"rtsp://shop")
            self.assertFalse((app / "zone.json").exists())
            self.assertEqual((app / "windows" / "run.bat").read_bytes(), b"running")
            self.assertFalse((app / ".venv").exists())
            self.assertEqual((app / "backup" / "vision-v1" / "detect.py").read_bytes(), b"old")
            self.assertEqual((app / "version.txt").read_text(), "vision-v2")


class Lock(unittest.TestCase):
    def test_second_updater_does_not_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = lock(Path(tmp))
            self.assertIsNotNone(first)
            self.assertIsNone(lock(Path(tmp)))
            first.close()
            again = lock(Path(tmp))
            self.assertIsNotNone(again)
            again.close()


class MakeUpdate(unittest.TestCase):
    def test_zip_passes_the_updater_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / "actions.json"
            model.write_text("{}")
            path = make_update.build(Path(tmp) / "dist", model)
            z = check_zip(path.read_bytes(), (path.parent / (path.name + ".sha256")).read_text())
            names = z.namelist()
            self.assertIn("updater.py", names)
            self.assertIn("models/actions.json", names)
            self.assertIn("windows/show.bat", names)
            self.assertIn("shelf_setup.html", names)
            self.assertNotIn("windows/run.bat", names)
            self.assertNotIn("windows/shelf-run.bat", names)


if __name__ == "__main__":
    unittest.main()
