// One person's suspicion score per frame: body signals + head turns + hand rule events + action model -> score.
// Shared by the browser demo (main.js) and tools/replay.mjs so both score the same way. Pure: no DOM.
import { createBodyState, stepBody } from './body-signals.js';
import { createHeadState, stepHead } from './head-turn.js';
import { SCORE_DEFAULTS, createScore, signalFromEvent, stepScore } from './score.js';

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {import('./rules.js').Polygon} Polygon
 * @typedef {import('./rules.js').RuleEvent} RuleEvent
 * @typedef {import('./score.js').Signal} Signal
 * @typedef {import('./score.js').ScoreAlert} ScoreAlert
 * @typedef {{body: import('./body-signals.js').BodyState, head: import('./head-turn.js').HeadState,
 *            score: import('./score.js').ScoreState}} SuspicionState
 */

export const ALERT_THRESHOLD = SCORE_DEFAULTS.alertThreshold;

/** @returns {SuspicionState} */
export function createSuspicion() {
  return { body: createBodyState(), head: createHeadState(), score: createScore() };
}

/**
 * @param {SuspicionState} state @param {Landmark[] | null} lms @param {Polygon | null} shelf
 * @param {RuleEvent[]} ruleEvents hand events from stepFrame this frame @param {number} now
 * @param {boolean} [isModelHit] the action model fired for this person this frame (action-watch.js)
 * @returns {{state: SuspicionState, score: number, signals: Signal[], alert: ScoreAlert | null}}
 */
export function stepSuspicion(state, lms, shelf, ruleEvents, now, isModelHit = false) {
  const bodyStep = stepBody(state.body, lms, shelf, now);
  const headStep = stepHead(state.head, lms, now);
  /** @type {Signal[]} */
  const signals = [...bodyStep.signals];
  if (headStep.fired) signals.push('head_turn');
  for (const event of ruleEvents) {
    const signal = signalFromEvent(event);
    if (signal) signals.push(signal);
  }
  if (isModelHit) signals.push(shelf ? 'model_conceal' : 'model_alone');
  const scored = stepScore(state.score, signals, now);
  return {
    state: { body: bodyStep.state, head: headStep.state, score: scored.state },
    score: scored.score,
    signals,
    alert: scored.alert,
  };
}
