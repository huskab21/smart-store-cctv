import unittest

from detect import parse_zone


class ParseZoneTest(unittest.TestCase):
    def test_scales_to_pixels(self):
        zone = parse_zone('[{"x":0,"y":0},{"x":1,"y":0},{"x":0.5,"y":0.5}]', 640, 480)
        self.assertEqual(zone.tolist(), [[0, 0], [640, 0], [320, 240]])

    def test_rejects_bad_zones(self):
        for text in ('[{"x":0,"y":0},{"x":1,"y":1}]', '[{"x":2,"y":0},{"x":1,"y":0},{"x":0,"y":1}]', '{"x":0}'):
            with self.assertRaises((ValueError, KeyError, TypeError)):
                parse_zone(text, 640, 480)


if __name__ == "__main__":
    unittest.main()
