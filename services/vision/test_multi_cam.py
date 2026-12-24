"""multi_cam.py without cameras: URLs per channel, cameras.txt, rate.txt and the detect.py command.

    python test_multi_cam.py
"""

import tempfile
import unittest
from pathlib import Path

import multi_cam as mc

BASE = "rtsp://u:p@192.168.1.107:554/cam/realmonitor?channel=1&subtype=1"


class MultiCam(unittest.TestCase):
    def test_channel_replaced(self):
        self.assertEqual(mc.channel_url(BASE, 14), "rtsp://u:p@192.168.1.107:554/cam/realmonitor?channel=14&subtype=1")

    def test_url_without_channel_is_refused(self):
        with self.assertRaises(ValueError):
            mc.channel_url("rtsp://x/Streaming/Channels/101", 2)

    def test_channels_and_rate_files(self):
        d = Path(tempfile.mkdtemp())
        (d / "cameras.txt").write_text("1, 2,4\n5 7", encoding="utf-8")
        self.assertEqual(mc.read_channels(d / "cameras.txt"), [1, 2, 4, 5, 7])
        self.assertEqual(mc.read_channels(d / "none.txt"), [])
        self.assertEqual(mc.read_rate(d / "none.txt"), 0.5)
        (d / "rate.txt").write_text("0.3\n", encoding="utf-8")
        self.assertEqual(mc.read_rate(d / "rate.txt"), 0.3)

    def test_command_names_the_camera_and_its_zone(self):
        cmd = mc.command(BASE, 5, 0.5)
        self.assertIn("channel=5&", cmd[2])
        self.assertEqual(cmd[cmd.index("--camera") + 1], "5")
        self.assertTrue(cmd[cmd.index("--zone") + 1].endswith("ch5.json"))
        self.assertEqual(cmd[cmd.index("--rate") + 1], "0.5")
        self.assertEqual(cmd[cmd.index("--threshold") + 1], "10")
        self.assertEqual(mc.command(BASE, 5, 0.5, threshold=13)[-1], "13")
        self.assertIn("subtype=1", cmd[2])
        self.assertIn("channel=5&subtype=0", mc.command(BASE, 5, 0.5, main=True)[2])
        self.assertNotIn("--no-alerts", cmd)
        self.assertIn("--no-alerts", mc.command(BASE, 5, 0.5, quiet=True))
        self.assertNotIn("--face-photo", cmd)
        self.assertIn("--face-photo", mc.command(BASE, 5, 0.5, faces=True))


if __name__ == "__main__":
    unittest.main()
