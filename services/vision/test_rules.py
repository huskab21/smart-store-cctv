"""Same cases as landing/demo/rules.test.js, so the Python port stays in step with the demo."""

import unittest

import numpy as np

from poses import crop_box, to_frame
from rules import L_HIP, L_INDEX, L_SHOULDER, L_WRIST, NOSE, R_HIP, R_SHOULDER, Hand, Rules, body_zones, classify_zone, step_hand, step_person

CFG = Rules()


def run(steps, cfg=CFG):
    """Feed [(zone, ms)] at 50 ms steps, like the JS test helper; return event names."""
    state, now, events = Hand(), 0, []
    for zone, ms in steps:
        for _ in range(0, ms, 50):
            now += 50
            state, event = step_hand(state, zone, now, cfg)
            if event:
                events.append(event)
    return events


def front_pose(wrist=(0.5, 0.9)):
    """Facing the camera: shoulders y 0.3, hips y 0.6 (torso 0.3)."""
    lms = [(0.0, 0.0, 0.0)] * 33
    for i, p in {NOSE: (0.5, 0.2), L_SHOULDER: (0.6, 0.3), R_SHOULDER: (0.4, 0.3), L_HIP: (0.58, 0.6), R_HIP: (0.42, 0.6),
                 L_WRIST: wrist}.items():
        lms[i] = (*p, 1.0)
    return lms


class StateMachineTest(unittest.TestCase):
    def test_shelf_then_hiding_place_is_suspicious(self):
        self.assertEqual(run([("shelf", 500), ("none", 300), ("pocket", 600)]), ["picked", "suspicious:pocket"])
        self.assertEqual(run([("shelf", 400), ("bag", 500)]), ["picked", "suspicious:bag"])
        self.assertEqual(run([("shelf", 400), ("chest", 500)]), ["picked", "suspicious:chest"])

    def test_normal_moves(self):
        self.assertEqual(run([("none", 500), ("pocket", 1500)]), ["hand_in_pocket"])
        self.assertEqual(run([("shelf", 200), ("none", 200), ("pocket", 800)]), ["hand_in_pocket"])
        swing = [("none", 200), ("pocket", 150), ("none", 200), ("pocket", 150)]
        self.assertEqual(run([("shelf", 400), *swing, *swing]), ["picked"])
        self.assertEqual(run([("shelf", 400), ("none", 500), ("shelf", 400), ("none", 300), ("pocket", 800)]),
                         ["picked", "put_back", "hand_in_pocket"])
        self.assertEqual(run([("shelf", 400), ("none", 9000), ("pocket", 800)]), ["picked", "hold_timeout", "hand_in_pocket"])

    def test_repick_a_hand_that_stays_at_the_shelf_after_a_put_back_picks_again(self):
        # School camera, 2026-12-21 14:55: a hand touched the desk, came back to it ("put_back") and in that same
        # reach took earphones and hid them under the jacket. No second "picked", so no alert.
        steps = [("shelf", 400), ("none", 500), ("shelf", 1000), ("chest", 500)]
        self.assertEqual(run(steps), ["picked", "put_back"])  # the default, as rules.js
        self.assertEqual(run(steps, Rules(repick=True)), ["picked", "put_back", "picked", "suspicious:chest"])
        back = [("shelf", 400), ("none", 500), ("shelf", 400), ("none", 300), ("pocket", 800)]  # put back, then leave
        self.assertEqual(run(back, Rules(repick=True)), ["picked", "put_back", "hand_in_pocket"])

    def test_quick_pick_a_short_reach_is_a_pick_but_put_back_keeps_its_dwell(self):
        # School camera, 2026-12-22 17:34, 17:35: live runs at ~3.6 pictures/s, a grab seen on two of them is < 300 ms.
        grab = [("shelf", 250), ("chest", 500)]
        self.assertEqual(run(grab), [])  # the default, as rules.js
        self.assertEqual(run(grab, Rules(quick_pick_ms=180)), ["picked", "suspicious:chest"])
        cross = [("shelf", 250), ("none", 200), ("shelf", 200), ("chest", 500)]  # the holding hand crosses the zone
        self.assertEqual(run(cross, Rules(quick_pick_ms=180)), ["picked", "suspicious:chest"])

    def test_hide_grace_one_shelf_picture_does_not_restart_the_hiding_dwell(self):
        # Same visit: the hand lay on the chest for 2 s but one picture in the middle read "shelf" (the desk behind
        # him), so the 900 ms dwell of that camera never filled.
        steps = [("shelf", 400), ("chest", 250), ("shelf", 50), ("chest", 250)]
        self.assertEqual(run(steps), ["picked"])
        self.assertEqual(run(steps, Rules(hide_grace=True)), ["picked", "suspicious:chest"])
        back = [("shelf", 400), ("chest", 250), ("shelf", 600)]  # really back at the shelf: still a put_back
        self.assertEqual(run(back, Rules(hide_grace=True)), ["picked", "put_back"])

    def test_pocket_to_chest_is_one_hiding_move(self):
        self.assertEqual(run([("shelf", 400), ("pocket", 250), ("chest", 250)]), ["picked", "suspicious:chest"])

    def test_five_fps_with_one_missed_pose_still_fires(self):
        cfg = Rules(drop_grace_ms=300)  # what detect.py sets at --rate 5
        state, events = Hand(), []
        for i, zone in enumerate(["shelf"] * 3 + ["pocket", "none", "pocket", "pocket"]):
            state, event = step_hand(state, zone, (i + 1) * 200, cfg)
            events += [event] if event else []
        self.assertEqual(events, ["picked", "suspicious:pocket"])


class ZonesTest(unittest.TestCase):
    def test_wrist_at_hip_is_pocket_and_at_belly_is_chest(self):
        body = body_zones(front_pose(), CFG)
        self.assertEqual(classify_zone((0.58, 0.63), body, [(0, 0), (1, 0), (1, 0.1)], [], True), "pocket")
        self.assertEqual(classify_zone((0.5, 0.45), body, [(0, 0), (1, 0), (1, 0.1)], [], True), "chest")

    def test_own_body_first_a_hand_on_the_body_is_not_at_the_shelf_behind_it(self):
        # School camera, 2026-12-21: a man leaning on the painted desk took his phone out of his pocket; in the
        # picture his hands lay over the desk behind him, so both were "picked" and the pocket made it a theft.
        body, desk = body_zones(front_pose(), CFG), [(0, 0.3), (1, 0.3), (1, 0.8), (0, 0.8)]
        self.assertEqual(classify_zone((0.58, 0.63), body, desk, [], False), "shelf")  # the default: shelf wins
        self.assertEqual(classify_zone((0.58, 0.63), body, desk, [], False, True), "pocket")
        self.assertEqual(classify_zone((0.5, 0.45), body, desk, [], False, True), "chest")
        self.assertEqual(classify_zone((0.9, 0.5), body, desk, [], False, True), "shelf")  # reached away from the body

    def test_side_view_chest_reaches_toward_the_nose(self):
        lms = front_pose()
        for i, p in {L_SHOULDER: (0.5, 0.3), R_SHOULDER: (0.5, 0.3), L_HIP: (0.5, 0.6), R_HIP: (0.5, 0.6), NOSE: (0.6, 0.2)}.items():
            lms[i] = (*p, 1.0)
        x1, _, x2, _ = body_zones(lms, CFG)[1]
        self.assertGreater(x2 - 0.5, 0.5 - x1)  # box reaches further on the nose side

    def test_person_takes_from_shelf_and_hides(self):
        shelf = [(0.7, 0.0), (1.0, 0.0), (1.0, 1.0), (0.7, 1.0)]
        hands, events, now = {}, [], 0
        for wrist in [(0.8, 0.5)] * 4 + [(0.58, 0.63)] * 4:
            now += 200
            lms = front_pose(wrist)
            lms[L_INDEX] = (*wrist, 1.0)
            hands, found = step_person(hands, lms, shelf, now, Rules(drop_grace_ms=300))
            events += found
        self.assertEqual(events, [("left", "picked"), ("left", "suspicious:pocket")])


class CropTest(unittest.TestCase):
    def test_crop_landmarks_map_back_to_the_frame(self):
        crop = crop_box(np.array([100, 100, 200, 300]), 640, 480)
        self.assertEqual(crop, (85, 70, 215, 330))
        (x, y, v), = to_frame([(0.5, 0.5, 0.9)], crop, 640, 480)
        self.assertAlmostEqual(x, 150 / 640)
        self.assertAlmostEqual(y, 200 / 480)


if __name__ == "__main__":
    unittest.main()
