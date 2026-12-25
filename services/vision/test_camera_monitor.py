import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

import camera_monitor as cm


class TheftPicture(unittest.TestCase):
    def test_theft_goes_to_the_list_with_its_picture_and_a_click_enlarges_it(self):
        m = cm.Monitor()
        try:
            first = np.full((360, 640, 3), 90, np.uint8)
            m.readers[m.channels[0]] = type("Reader", (), {"read": lambda self: first})()
            m.add_theft(m.channels[0], "11:02 Камер 1: СЭЖИГТЭЙ · оноо 10 (#63)")
            self.assertIn("СЭЖИГТЭЙ", m.events.get("1.0", "1.end"))
            (name,) = m.snaps
            self.assertEqual(m.events.image_names(), (name,))
            m.show_snap(name)
            self.assertEqual(m.picture(m.channels[0])[0].shape, (360, 640, 3))
            # While a picture is enlarged the next theft still gets the camera's picture of its own moment
            # (2026-12-22: an alert showed an empty room, six minutes old).
            newer = np.full((360, 640, 3), 200, np.uint8)
            m.readers[m.channels[0]] = type("Reader", (), {"read": lambda self: newer})()
            m.add_theft(m.channels[0], "11:50 Камер 1: СЭЖИГТЭЙ · оноо 10 (#21)")
            latest = next(n for n in m.snaps if n != name)
            m.show_snap(latest)
            self.assertGreater(int(m.snap[2].mean()), 150)
            m.cache[m.channels[0]] = (0.0, newer)  # the camera stopped long ago: a line, no picture
            m.readers[m.channels[0]] = type("Reader", (), {"read": lambda self: None})()
            m.add_theft(m.channels[0], "12:10 Камер 1: СЭЖИГТЭЙ · оноо 10 (#30)")
            self.assertEqual(len(m.snaps), 2)
            m.bar_text()
            self.assertIn("буцах", m.live_button.cget("text"))
            m.live_button.invoke()  # the bar's button leads back to the live picture
            self.assertIsNone(m.snap)
            m.bar_text()
            self.assertIn("Зогсоох", m.live_button.cget("text"))
            for i in range(cm.MAX_EVENTS):  # pushed off the list: the picture is let go
                m.add_line(str(i), "info")
            self.assertEqual(m.snaps, {})
        finally:
            m.root.destroy()


class SuspectPicture(unittest.TestCase):
    def test_theft_shows_the_suspect_and_the_button_enlarges_the_newest(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(cm, "SUSPECTS", Path(tmp)):
            m = cm.Monitor()
            try:
                m.show_suspect()
                self.assertIsNone(m.snap)
                self.assertIn("алга", m.events.get("1.0", "1.end"))
                for name, grey in (("ch5-20261223-235959-9-face.jpg", 60), ("ch2-20261224-101500-3-body.jpg", 200)):
                    jpg = cv2.imencode(".jpg", np.full((600, 200, 3), grey, np.uint8))[1]
                    (Path(tmp) / name).write_bytes(jpg.tobytes())
                m.add_theft(m.channels[0], "10:15 theft", "ch2-20261224-101500-3-body.jpg")
                self.assertEqual(m.events.get("1.0", "1.end"), "10:15 theft")
                self.assertEqual(m.events.get("2.0", "2.end"), cm.NO_FACE)
                (name,) = m.snaps
                self.assertLessEqual(m.snaps[name][0].height(), cm.FACE_MAX_H)
                m.add_theft(m.channels[0], "10:16 theft", "gone.jpg")  # the file is missing: the line still comes
                self.assertEqual(m.events.get("1.0", "1.end"), "10:16 theft")
                m.show_suspect()
                self.assertEqual(m.snap[0], 2)
                self.assertGreater(int(m.snap[2].mean()), 150)
                self.assertIn("12/24 10:15", m.snap[1])
                m.tick()  # draws it
            finally:
                m.root.destroy()


class Verdict(unittest.TestCase):
    def test_answer_is_saved_can_be_changed_and_is_counted(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(cm, "VERDICTS", Path(tmp) / "verdicts.csv"):
            m = cm.Monitor()
            try:
                for track in (3, 4):
                    m.add_theft(m.channels[0], "theft", "", {"at": "2026-12-25 11:02:03", "track": track, "score": 10, "signals": ["a", "b"]})
                rows = [m.root.nametowidget(w) for w in m.events.window_names()]
                self.assertEqual(len(rows), 2)
                yes, no = rows[0].winfo_children()
                yes.invoke()
                no.invoke()  # a changed mind: one alert, the last answer
                self.assertIn("0 / 1", m.right.cget("text"))
                rows[1].winfo_children()[0].invoke()
                self.assertIn("1 / 2 (50%)", m.right.cget("text"))
                with mock.patch.object(cm.verdicts, "save", side_effect=PermissionError):  # open in Excel
                    yes.invoke()
                self.assertIn("хадгалагдсангүй", m.events.get("1.0", "1.end"))
                self.assertIn("1 / 2", m.right.cget("text"))
            finally:
                m.root.destroy()


class Stopped(unittest.TestCase):
    def test_a_camera_that_stops_and_comes_back_is_listed_once_each(self):
        m = cm.Monitor()
        try:
            ch = m.channels[0]
            m.channels = [ch]
            pictures = []
            m.readers[ch] = type("Reader", (), {"read": lambda self: pictures.pop() if pictures else None})()
            before = m.events.get("1.0", "end")
            m.note_stopped()  # just opened: not yet
            self.assertEqual(m.events.get("1.0", "end"), before)
            m.began -= cm.STOPPED_S + 1
            m.note_stopped()
            m.note_stopped()
            self.assertEqual(m.events.get("1.0", "end").count("зогссон"), 1)
            pictures.append(np.zeros((360, 640, 3), np.uint8))
            m.note_stopped()
            self.assertIn("сэргэлээ", m.events.get("1.0", "1.end"))
        finally:
            m.root.destroy()


PHOTO = Path(cm.APP) / "watchlist" / "turshilt.jpg"  # this PC's own test face


@unittest.skipUnless(PHOTO.exists(), "no face photo on this PC")
class Enroll(unittest.TestCase):
    def test_button_saves_the_face_on_screen_and_the_running_watch_picks_it_up(self):
        from faces import FaceWatch

        face = cv2.imread(str(PHOTO))
        m = cm.Monitor()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                m.watchlist = Path(tmp)
                m.snap = (m.channels[0], "", np.full((360, 640, 3), 90, np.uint8))  # nobody in the picture
                m.enroll()
                self.assertEqual(list(m.watchlist.iterdir()), [])
                scene = np.full((720, 1280, 3), 90, np.uint8)
                scene[100 : 100 + face.shape[0], 300 : 300 + face.shape[1]] = face
                m.snap = (m.channels[0], "", scene)
                m.enroll()
                (first,) = m.watchlist.glob("*.jpg")
                watch = FaceWatch(m.watchlist, 0.363)
                self.assertEqual(watch.match(face)[0], first.stem)
                os.utime(m.watchlist, (1, 1))  # as if the folder changed: the watch reads it again
                first.rename(first.with_name("other.jpg"))
                os.utime(m.watchlist, (2, 2))
                self.assertEqual(watch.match(face)[0], "other")
        finally:
            m.root.destroy()


if __name__ == "__main__":
    unittest.main()
