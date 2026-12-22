"""Concealment rules, ported from landing/demo/rules.js (PR #38 version): shelf -> pocket / chest / bag = suspicious.

Pure: no models. Landmarks are MediaPipe's 33 points as (x, y, visibility), x and y in 0..1 of the full frame.
Keep in step with rules.js: same zones, same state machine, same defaults.
"""

import math
from dataclasses import dataclass, replace

NOSE, L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST, L_INDEX, R_INDEX, L_HIP, R_HIP = 0, 11, 12, 15, 16, 19, 20, 23, 24
SIDES = ("left", "right")
HIDE_PLACES = ("pocket", "chest", "bag")

Point = tuple[float, float]
Landmarks = list[tuple[float, float, float]]


@dataclass(frozen=True)
class Rules:
    min_visibility: float = 0.5
    shelf_dwell_ms: float = 300  # hand must stay this long in the shelf to count as "picked"
    conceal_dwell_ms: float = 400  # hand must stay this long in pocket/chest/bag (arm swing is shorter)
    pocket_dwell_ms: float = 600  # empty hand in pocket this long => "hand in pocket (normal)"
    hold_timeout_ms: float = 8000  # item still in hand after this => forget it (normal shopping)
    pocket_radius: float = 0.22  # x torso height
    pocket_drop: float = 0.12  # pocket centre below the hip, x torso height
    chest_shrink: float = 0.2  # chest box is the torso box shrunk by this share on each side
    min_chest_width: float = 0.5  # x torso height; keeps the chest box usable in side views
    side_reach: float = 0.3  # side view: chest box reaches this far (x torso) in front of the body (hoodie pocket)
    aspect: float = 1  # frame width / height: zones are sized in pixels
    drop_grace_ms: float = 200  # a hand lost for less than this keeps its zone
    cooldown_ms: float = 1500  # after an alert, ignore idle events this long
    # Python only, off like rules.js: an empty hand on the person's own pocket or chest is not at the shelf, even
    # where the picture puts the painted zone behind it (detect.py --own-body-first, a camera that looks along the shelf).
    own_body_first: bool = False
    # Python only, off like rules.js: a hand that stays at the shelf after putting an item back may take the next one
    # in the same reach (detect.py --repick). Without it that second item is never "picked" and hiding it is not seen.
    repick: bool = False
    # Python only, off like rules.js: one picture where the hiding hand reads as "shelf" (the painted zone behind the
    # body) is a blip like a lost hand, not the end of the hiding move (detect.py --hide-grace).
    hide_grace: bool = False
    # Python only, off like rules.js: > 0 = the dwell for "picked" alone (detect.py --quick). "put_back" keeps
    # shelf_dwell_ms: a holding hand crosses the painted zone on its way to the pocket.
    quick_pick_ms: float = 0


@dataclass(frozen=True)
class Hand:
    phase: str = "idle"  # idle | holding
    zone: str = "none"  # shelf | pocket | chest | bag | none
    zone_since: float = 0
    last_seen: float = 0
    fired: bool = False
    holding_since: float = 0
    left_shelf: bool = False
    cooldown_until: float = 0


def _visible(lms: Landmarks, i: int, cfg: Rules) -> bool:
    return lms[i][2] >= cfg.min_visibility


def hand_point(lms: Landmarks, side: str, cfg: Rules) -> Point | None:
    """Middle of wrist and index knuckle: closer to where the item is held."""
    wrist, index = (L_WRIST, L_INDEX) if side == "left" else (R_WRIST, R_INDEX)
    if not _visible(lms, wrist, cfg):
        return None
    if not _visible(lms, index, cfg):
        return lms[wrist][0], lms[wrist][1]
    return (lms[wrist][0] + lms[index][0]) / 2, (lms[wrist][1] + lms[index][1]) / 2


def body_zones(lms: Landmarks, cfg: Rules) -> tuple[list[tuple[float, float, float, float]], tuple[float, float, float, float]] | None:
    """Pocket ellipses (cx, cy, rx, ry) near each hip and a chest box (x1, y1, x2, y2)."""
    if not all(_visible(lms, i, cfg) for i in (L_SHOULDER, R_SHOULDER, L_HIP, R_HIP)):
        return None
    ls, rs, lh, rh = lms[L_SHOULDER], lms[R_SHOULDER], lms[L_HIP], lms[R_HIP]
    a = cfg.aspect
    torso = math.hypot(((ls[0] + rs[0]) / 2 - (lh[0] + rh[0]) / 2) * a, (ls[1] + rs[1]) / 2 - (lh[1] + rh[1]) / 2)
    if torso < 0.02:
        return None
    r, drop = cfg.pocket_radius * torso, cfg.pocket_drop * torso
    pockets = [(h[0], h[1] + drop, r / a, r) for h in (lh, rh)]
    x1, x2 = min(ls[0], rs[0], lh[0], rh[0]), max(ls[0], rs[0], lh[0], rh[0])
    y1, y2 = min(ls[1], rs[1]), max(lh[1], rh[1])
    sx, sy = (x2 - x1) * cfg.chest_shrink, (y2 - y1) * cfg.chest_shrink
    cx1, cy1, cx2, cy2 = x1 + sx, y1 + sy, x2 - sx, y2 - sy
    min_half = cfg.min_chest_width * torso / 2 / a
    mid = (cx1 + cx2) / 2
    if cx2 - cx1 >= 2 * min_half:
        return pockets, (cx1, cy1, cx2, cy2)
    # Side view: shoulders and hips line up and the box collapses. Widen it, then reach toward the nose.
    cx1, cx2 = mid - min_half, mid + min_half
    if _visible(lms, NOSE, cfg):
        reach = cfg.side_reach * torso / a
        if lms[NOSE][0] > mid:
            cx2 += reach
        else:
            cx1 -= reach
    return pockets, (cx1, cy1, cx2, cy2)


def in_polygon(p: Point, poly: list[Point]) -> bool:
    """Even-odd ray cast, so concave outlines work too."""
    inside, j = False, len(poly) - 1
    for i in range(len(poly)):
        (ax, ay), (bx, by) = poly[i], poly[j]
        if (ay > p[1]) != (by > p[1]) and p[0] < (bx - ax) * (p[1] - ay) / (by - ay) + ax:
            inside = not inside
        j = i
    return inside


def _in_rect(p: Point, r: tuple[float, float, float, float]) -> bool:
    return min(r[0], r[2]) <= p[0] <= max(r[0], r[2]) and min(r[1], r[3]) <= p[1] <= max(r[1], r[3])


def classify_zone(hand: Point | None, body, shelf: list[Point], bags: list, holding: bool, body_first: bool = False) -> str:
    """Shelf wins for an empty hand; while holding, hiding places win (the body overlaps the shelf outline).
    body_first (Rules.own_body_first): hiding places win for an empty hand too."""
    if hand is None:
        return "none"
    in_shelf = in_polygon(hand, shelf)
    if in_shelf and not holding and not body_first:
        return "shelf"
    if any(_in_rect(hand, b) for b in bags):
        return "bag"
    if body and any(((hand[0] - cx) / rx) ** 2 + ((hand[1] - cy) / ry) ** 2 <= 1 for cx, cy, rx, ry in body[0]):
        return "pocket"
    if body and _in_rect(hand, body[1]):
        return "chest"
    return "shelf" if in_shelf else "none"


def step_hand(prev: Hand, zone: str, now: float, cfg: Rules) -> tuple[Hand, str | None]:
    """idle -(dwell in shelf)-> holding -(dwell in pocket/chest/bag)-> 'suspicious:<place>'.

    Other events: picked, put_back, hold_timeout, hand_in_pocket.
    """
    blip = zone == "none" or (cfg.hide_grace and zone == "shelf" and prev.phase == "holding" and prev.zone in HIDE_PLACES)
    if blip and prev.zone != "none" and now - prev.last_seen < cfg.drop_grace_ms:
        return prev, None  # short loss of the hand: keep the zone, never fire on a guessed frame
    s = replace(prev, last_seen=now)
    same_move = zone in HIDE_PLACES and s.zone in HIDE_PLACES  # pocket <-> chest <-> bag is one hiding move
    if zone != s.zone and not same_move:
        s = replace(s, zone_since=now, fired=False)
    s = replace(s, zone=zone)
    dwell = now - s.zone_since

    if s.phase == "idle":
        if s.fired or now < s.cooldown_until:
            return s, None
        if zone == "shelf" and dwell >= (cfg.quick_pick_ms or cfg.shelf_dwell_ms):
            return replace(s, fired=True, phase="holding", holding_since=now, left_shelf=False), "picked"
        if zone == "pocket" and dwell >= cfg.pocket_dwell_ms:
            return replace(s, fired=True), "hand_in_pocket"
        return s, None

    if zone != "shelf":
        s = replace(s, left_shelf=True)
    if s.fired:
        return s, None
    if zone == "shelf" and s.left_shelf and dwell >= cfg.shelf_dwell_ms:
        return replace(s, fired=not cfg.repick, phase="idle", zone_since=now), "put_back"
    if zone in HIDE_PLACES and dwell >= cfg.conceal_dwell_ms:
        return replace(s, fired=True, phase="idle", cooldown_until=now + cfg.cooldown_ms), f"suspicious:{zone}"
    if zone != "shelf" and now - s.holding_since > cfg.hold_timeout_ms:
        return replace(s, phase="idle"), "hold_timeout"
    return s, None


def step_person(hands: dict[str, Hand], lms: Landmarks | None, shelf: list[Point], now: float,
                cfg: Rules) -> tuple[dict[str, Hand], list[tuple[str, str]]]:
    """One frame for one tracked person (the tracker keeps identity). Returns new hands and (side, event) pairs."""
    body = body_zones(lms, cfg) if lms else None
    out, events = {}, []
    for side in SIDES:
        prev = hands.get(side) or Hand(zone_since=now, last_seen=now)
        point = hand_point(lms, side, cfg) if lms else None
        # shortcut: no bag boxes (the demo finds bags with EfficientDet); add RF-DETR handbag/backpack when bags matter.
        state, event = step_hand(prev, classify_zone(point, body, shelf, [], prev.phase == "holding", cfg.own_body_first), now, cfg)
        out[side] = state
        if event:
            events.append((side, event))
    return out, events
