import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import camera_monitor as cm
import multi_cam as mc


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


class FacePhotoSwitch(unittest.TestCase):
    def test_button_switches_the_file_multi_cam_reads(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(cm, "APP", Path(tmp)), mock.patch.object(mc, "APP", Path(tmp)):
            m = cm.Monitor()
            try:
                self.assertIn("унтраалттай", m.face_button.cget("text"))
                m.face_button.invoke()
                self.assertTrue(mc.face_photo())
                self.assertIn("АСААЛТТАЙ", m.face_button.cget("text"))
                m.face_button.invoke()
                self.assertFalse(mc.face_photo())
                self.assertIn("унтраалттай", m.face_button.cget("text"))
            finally:
                m.root.destroy()


PHOTO = Path(cm.APP) / "watchlist" / "turshilt.jpg"  # this PC's own test face


@unittest.skipUnless(PHOTO.exists(), "no face photo on this PC")
class Enroll(unittest.TestCase):
    def test_button_saves_the_face_on_screen_and_the_running_watch_picks_it_up(self):
        import cv2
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
