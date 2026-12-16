// Per-person suspicion score (docs/specs/suspicion-score.md): signals add points inside a sliding
// window; an alert fires when the window total reaches the threshold. Pure: no DOM.

/**
 * @typedef {import('./rules.js').RuleEvent} RuleEvent
 * @typedef {'shelf_reach'|'shelf_to_conceal'|'shelf_loiter'|'head_turn'|'crouch'|'exit_no_checkout'|'model_conceal'|'model_alone'} Signal
 * @typedef {{signal: Signal, points: number, t: number}} Entry
 * @typedef {{entries: Entry[], lastBySignal: Partial<Record<Signal, number>>, alertCooldownUntil: number}} ScoreState
 * @typedef {{score: number, signals: Signal[]}} ScoreAlert
 */

// 10 points or more in the window = theft (owner's rule, 2026-12-16); under 10 nothing is reported as theft.
// The points are the old 1 / 3 / 4 scale moved to 3 / 7 / 10, which keeps every alert decision of the old
// threshold 4: one sign 3, three small signs 9, conceal alone 7 stay under; reach + conceal 10, four small signs 12 reach it.
export const SCORE_DEFAULTS = Object.freeze({
  scoreWindowMs: 30_000,
  alertThreshold: 10,
  alertCooldownMs: 20_000,
  signalCooldownMs: 10_000,
  ptsShelfReach: 3,
  ptsShelfConceal: 7,
  ptsShelfLoiter: 3,
  ptsHeadTurn: 3,
  ptsCrouch: 3,
  ptsExitNoCheckout: 7,
  ptsModelConceal: 7, // the action model saw a hiding movement, shelf drawn: still needs a reach to the shelf (or another signal)
  ptsModelAlone: 10, // same with no shelf drawn: the model is the only detector, so it alerts on its own
});

/** @param {Signal} signal @param {typeof SCORE_DEFAULTS} cfg @returns {number} */
function pointsFor(signal, cfg) {
  const table = {
    shelf_reach: cfg.ptsShelfReach,
    shelf_to_conceal: cfg.ptsShelfConceal,
    shelf_loiter: cfg.ptsShelfLoiter,
    head_turn: cfg.ptsHeadTurn,
    crouch: cfg.ptsCrouch,
    exit_no_checkout: cfg.ptsExitNoCheckout,
    model_conceal: cfg.ptsModelConceal,
    model_alone: cfg.ptsModelAlone,
  };
  return table[signal];
}

/** Hand rule events that are score signals today. @param {RuleEvent} event @returns {Signal | null} */
export function signalFromEvent(event) {
  if (event.type === 'picked') return 'shelf_reach';
  if (event.type === 'suspicious') return 'shelf_to_conceal';
  return null;
}

/** @returns {ScoreState} */
export function createScore() {
  return { entries: [], lastBySignal: {}, alertCooldownUntil: 0 };
}

/**
 * @param {ScoreState} state @param {Signal[]} signals seen this frame @param {number} now
 * @param {typeof SCORE_DEFAULTS} [cfg]
 * @returns {{state: ScoreState, score: number, alert: ScoreAlert | null}}
 */
export function stepScore(state, signals, now, cfg = SCORE_DEFAULTS) {
  const entries = state.entries.filter((e) => now - e.t <= cfg.scoreWindowMs);
  const lastBySignal = { ...state.lastBySignal };
  for (const signal of signals) {
    const last = lastBySignal[signal];
    if (last !== undefined && now - last < cfg.signalCooldownMs) continue; // one sustained signal must not stack
    lastBySignal[signal] = now;
    entries.push({ signal, points: pointsFor(signal, cfg), t: now });
  }
  const score = entries.reduce((sum, e) => sum + e.points, 0);
  let { alertCooldownUntil } = state;
  /** @type {ScoreAlert | null} */
  let alert = null;
  if (score >= cfg.alertThreshold && now >= alertCooldownUntil) {
    alert = { score, signals: [...new Set(entries.map((e) => e.signal))] };
    alertCooldownUntil = now + cfg.alertCooldownMs;
  }
  return { state: { entries, lastBySignal, alertCooldownUntil }, score, alert };
}
