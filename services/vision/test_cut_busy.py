import unittest

from cut_busy import best_windows


class BestWindows(unittest.TestCase):
    def test_picks_the_busiest_and_does_not_overlap(self):
        moved = [False] * 10 + [True] * 6 + [False] * 10 + [True] * 4 + [False] * 4
        self.assertEqual(best_windows(moved, 5, 2), [10, 25])

    def test_quiet_recording_gives_nothing(self):
        self.assertEqual(best_windows([False] * 100, 10, 3), [])

    def test_recording_shorter_than_a_window(self):
        self.assertEqual(best_windows([True] * 5, 10, 3), [])

    def test_never_more_than_asked(self):
        self.assertEqual(len(best_windows([True] * 100, 10, 3)), 3)


if __name__ == "__main__":
    unittest.main()
