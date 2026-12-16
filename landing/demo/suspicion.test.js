import { test } from 'node:test';
import assert from 'node:assert/strict';
import { LM } from './rules.js';
import { NOSE } from './head-turn.js';
import { createSuspicion, stepSuspicion } from './suspicion.js';

/** Standing person, shoulders 0.2 wide, nose offset noseRel from the shoulder centre. */
function pose(noseRel) {
  const lms = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }));
  lms[LM.L_SHOULDER] = { x: 0.6, y: 0.3, visibility: 1 };
  lms[LM.R_SHOULDER] = { x: 0.4, y: 0.3, visibility: 1 };
  lms[NOSE] = { x: 0.5 + noseRel, y: 0.2, visibility: 1 };
  return lms;
}

test('a conceal alone (7 points) only raises the score', () => {
  const out = stepSuspicion(createSuspicion(), pose(0), null, [{ type: 'suspicious', place: 'bag' }], 0);
  assert.equal(out.score, 7);
  assert.equal(out.alert, null);
  assert.deepEqual(out.signals, ['shelf_to_conceal']);
});

test('conceal + head turns reach the threshold and alert', () => {
  let out = stepSuspicion(createSuspicion(), pose(0), null, [{ type: 'suspicious', place: 'pocket' }], 0);
  const swings = [[400, 0.06], [800, -0.06], [1200, 0.06], [1600, -0.06]];
  /** @type {import('./score.js').ScoreAlert | null} */
  let alert = null;
  for (const [t, rel] of swings) {
    out = stepSuspicion(out.state, pose(rel), null, [], t);
    alert = alert ?? out.alert;
  }
  assert.equal(out.score, 10);
  assert.deepEqual(alert, { score: 10, signals: ['shelf_to_conceal', 'head_turn'] });
});

test('events that are not signals add nothing', () => {
  const out = stepSuspicion(createSuspicion(), null, null, [{ type: 'put_back' }], 0);
  assert.equal(out.score, 0);
  assert.deepEqual(out.signals, []);
});

test('a model hit is model_alone with no shelf, model_conceal beside one', () => {
  const alone = stepSuspicion(createSuspicion(), pose(0), null, [], 0, true);
  assert.deepEqual(alone.signals, ['model_alone']);
  assert.deepEqual(alone.alert, { score: 10, signals: ['model_alone'] });
  const shelf = [{ x: 0.7, y: 0.2 }, { x: 0.95, y: 0.2 }, { x: 0.95, y: 0.5 }];
  const beside = stepSuspicion(createSuspicion(), pose(0), shelf, [], 0, true);
  assert.deepEqual(beside.signals, ['model_conceal']);
  assert.equal(beside.score, 7);
  assert.equal(beside.alert, null);
});
