"""score.py: the same cases as landing/demo/score.test.js, so Python and the browser score alike.

    python test_score.py
"""

import unittest

from score import ALERT_THRESHOLD, ScoreState, signal_from_event, step_score, theft_text


class Score(unittest.TestCase):
    def test_threshold_is_10(self):
        self.assertEqual(ALERT_THRESHOLD, 10)

    def test_reach_and_conceal_alert_once(self):
        s, score, alert = step_score(ScoreState(), ["shelf_reach"], 1000)
        self.assertIsNone(alert)
        s, score, alert = step_score(s, ["shelf_to_conceal"], 2000)
        self.assertEqual(alert, {"score": 10, "signals": ["shelf_reach", "shelf_to_conceal"]})
        s, score, alert = step_score(s, [], 2100)
        self.assertIsNone(alert)  # cooldown

    def test_points_expire_after_30_s(self):
        s, _, _ = step_score(ScoreState(), ["shelf_reach"], 0)
        s, score, alert = step_score(s, ["shelf_to_conceal"], 31_000)
        self.assertEqual((score, alert), (7, None))

    def test_same_signal_once_per_10_s(self):
        s, score, _ = step_score(ScoreState(), ["crouch"], 0)
        for t in range(100, 5000, 100):
            s, score, _ = step_score(s, ["crouch"], t)
        self.assertEqual(score, 3)
        s, score, _ = step_score(s, ["crouch"], 10_000)
        self.assertEqual(score, 6)

    def test_conceal_alone_and_model_alone_beside_shelf_are_not_theft(self):
        self.assertIsNone(step_score(ScoreState(), ["shelf_to_conceal"], 0)[2])
        self.assertIsNone(step_score(ScoreState(), ["model_conceal"], 0)[2])

    def test_model_plus_reach_is_theft(self):
        s, _, _ = step_score(ScoreState(), ["model_conceal"], 0)
        _, _, alert = step_score(s, ["shelf_reach"], 500)
        self.assertEqual(alert, {"score": 10, "signals": ["model_conceal", "shelf_reach"]})

    def test_alerts_again_after_cooldown(self):
        s, _, alert = step_score(ScoreState(), ["shelf_reach", "shelf_to_conceal"], 0)
        self.assertTrue(alert)
        _, score, alert = step_score(s, ["crouch"], 20_000)
        self.assertEqual(score, 13)
        self.assertTrue(alert)

    def test_shop_can_raise_the_threshold(self):
        s, _, alert = step_score(ScoreState(), ["shelf_reach", "shelf_to_conceal"], 0, 13)
        self.assertIsNone(alert)  # 10 points: theft by default, not at 13
        _, score, alert = step_score(s, ["model_conceal"], 500, 13)
        self.assertEqual((score, alert["score"]), (17, 17))

    def test_events_map_to_signals(self):
        self.assertEqual(signal_from_event("picked"), "shelf_reach")
        self.assertEqual(signal_from_event("suspicious:pocket"), "shelf_to_conceal")
        self.assertIsNone(signal_from_event("put_back"))

    def test_text_matches_the_browser(self):
        self.assertEqual(theft_text({"score": 10, "signals": ["shelf_reach", "model_conceal"]}),
                         "Хулгай (оноо 10): тавиураас авсан, AI загвар нуух хөдөлгөөн харсан")


if __name__ == "__main__":
    unittest.main()
