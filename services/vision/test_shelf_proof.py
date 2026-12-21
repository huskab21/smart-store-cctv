"""shelf_proof: a hand over the shelf is a theft only if the shelf looks different after the person has gone.

    python test_shelf_proof.py
"""

import unittest

import numpy as np

from shelf_proof import ShelfProof

PERSON = np.array([[0.40, 0.20, 0.60, 0.90]])  # stands in front of the desk
HAND = (0.5, 0.5)


def desk(item: bool, light: int = 0) -> np.ndarray:
    frame = np.full((720, 1280, 3), 180, np.uint8)
    if item:
        frame[350:370, 620:660] = 40  # a dark phone on the light desk, under the hand
    return frame + light  # the whole picture brighter, the phone too


class Proof(unittest.TestCase):
    def visit(self, item_after: bool, light: int = 0) -> ShelfProof:
        proof = ShelfProof()
        proof.see(desk(True), np.empty((0, 4)))  # nobody yet
        body = desk(True)
        body[144:648, 512:768] = 20  # the person covers the item
        proof.see(body, PERSON)
        self.kept = proof.before(HAND)
        self.assertIsNone(proof.changed(self.kept))  # still in front: no answer yet
        proof.see(desk(item_after, light), np.empty((0, 4)))  # stepped away
        return proof

    def test_item_gone_is_a_change(self):
        self.assertIs(self.visit(item_after=False).changed(self.kept), True)

    def test_hand_only_rested_there(self):
        self.assertIs(self.visit(item_after=True).changed(self.kept), False)

    def test_the_light_changing_is_not_a_take(self):
        self.assertIs(self.visit(item_after=True, light=30).changed(self.kept), False)


if __name__ == "__main__":
    unittest.main()
