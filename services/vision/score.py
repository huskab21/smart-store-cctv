"""Per-person theft score, ported from landing/demo/score.js: signals add points inside a 30 s window and
10 points or more is theft (owner's rule, 2026-12-16). Under 10 nothing is reported as theft. Pure: no models.

Keep in step with score.js: same points, same window, same cooldowns (docs/specs/suspicion-score.md).
detect.py has three of the signals today: shelf_reach (rules "picked"), shelf_to_conceal (rules "suspicious:*")
and model_conceal (the action model; detect.py always has a shelf drawn). head_turn / crouch / loiter /
exit_no_checkout exist only in the browser demo so far.
"""

from dataclasses import dataclass, field

SCORE_WINDOW_MS = 30_000
ALERT_THRESHOLD = 10
ALERT_COOLDOWN_MS = 20_000
SIGNAL_COOLDOWN_MS = 10_000
POINTS = {
    "shelf_reach": 3,
    "shelf_to_conceal": 7,
    "shelf_loiter": 3,
    "head_turn": 3,
    "crouch": 2,  # owner, 2026-12-22
    "exit_no_checkout": 7,
    "model_conceal": 7,  # the action model beside a drawn shelf: needs a reach or another sign to reach 10
    "model_alone": 10,  # no shelf drawn: the model alone is theft
}
SIGNAL_TEXT = {
    "shelf_reach": "тавиураас авсан",
    "shelf_to_conceal": "нуусан",
    "shelf_loiter": "тавиурын дэргэд удаан зогссон",
    "head_turn": "эргэн тойрноо харсан",
    "crouch": "бөхийсөн",
    "exit_no_checkout": "кассаар ороогүй гарсан",
    "model_conceal": "AI загвар нуух хөдөлгөөн харсан",
    "model_alone": "AI загвар нуух хөдөлгөөн харсан",
}


@dataclass
class ScoreState:
    entries: list = field(default_factory=list)  # (signal, points, t_ms)
    last_by_signal: dict = field(default_factory=dict)
    alert_cooldown_until: float = 0


def signal_from_event(event: str) -> str | None:
    """Rules events (rules.step_hand) that are score signals."""
    if event == "picked":
        return "shelf_reach"
    if event.startswith("suspicious:"):
        return "shelf_to_conceal"
    return None


def step_score(state: ScoreState, signals: list[str], now_ms: float,
               threshold: int = ALERT_THRESHOLD) -> tuple[ScoreState, int, dict | None]:
    """(new state, window score, alert) where alert is {"score", "signals"} once the score reaches the threshold."""
    entries = [e for e in state.entries if now_ms - e[2] <= SCORE_WINDOW_MS]
    last = dict(state.last_by_signal)
    for signal in signals:
        if signal in last and now_ms - last[signal] < SIGNAL_COOLDOWN_MS:
            continue  # one sustained signal must not stack
        last[signal] = now_ms
        entries.append((signal, POINTS[signal], now_ms))
    score = sum(e[1] for e in entries)
    cooldown = state.alert_cooldown_until
    alert = None
    if score >= threshold and now_ms >= cooldown:
        alert = {"score": score, "signals": list(dict.fromkeys(e[0] for e in entries))}
        cooldown = now_ms + ALERT_COOLDOWN_MS
    return ScoreState(entries, last, cooldown), score, alert


def theft_text(alert: dict) -> str:
    """Same words as score-meter.js scoreAlertText."""
    return f"Хулгай (оноо {alert['score']}): " + ", ".join(dict.fromkeys(SIGNAL_TEXT[s] for s in alert["signals"]))
