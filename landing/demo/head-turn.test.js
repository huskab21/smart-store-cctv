import { test } from 'node:test';
import assert from 'node:assert/strict';
import { LM } from './rules.js';
import { NOSE, createHeadState, stepHead } from './head-turn.js';

/** Shoulders 0.2 wide (swing threshold 0.05), centred at cx. */
function pose(noseRel, cx = 0.5, noseVis = 1) {
  const lms = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }));
  lms[LM.L_SHOULDER] = { x: cx + 0.1, y: 0.3, visibility: 1 };
  lms[LM.R_SHOULDER] = { x: cx - 0.1, y: 0.3, visibility: 1 };
  lms[NOSE] = { x: cx + noseRel, y: 0.2, visibility: noseVis };
  return lms;
}

/** Feeds [t, noseRel, cx?] rows and returns the times the signal fired. */
function run(rows, vis = 1) {
  let s = createHeadState();
  const fired = [];
  for (const [t, rel, cx] of rows) {
    const out = stepHead(s, pose(rel, cx, vis), t);
    s = out.state;
    if (out.fired) fired.push(t);
  }
  return fired;
}

const SWINGS = [[0, 0], [400, 0.06], [800, -0.06], [1200, 0.06], [1600, -0.06]];

test('three fast left-right reversals fire once', () => {
  assert.deepEqual(run(SWINGS), [1600]);
});

test('small wiggles below the threshold do not fire', () => {
  assert.deepEqual(run(SWINGS.map(([t, r]) => [t, r / 3])), []);
});

test('slow swings fall out of the 5 s window', () => {
  assert.deepEqual(run(SWINGS.map(([t, r]) => [t * 8, r])), []);
});

test('walking sideways (nose and shoulders move together) does not fire', () => {
  assert.deepEqual(run(SWINGS.map(([t, r]) => [t, 0, 0.3 + r * 3])), []);
});

test('hidden nose never fires', () => {
  assert.deepEqual(run(SWINGS, 0.2), []);
});

test('the counter restarts after firing', () => {
  const more = [[2000, 0.06], [2400, -0.06], [2800, 0.06]];
  assert.deepEqual(run([...SWINGS, ...more]), [1600, 2800]);
});

test('no pose keeps state but lets old reversals expire', () => {
  let s = createHeadState();
  for (const [t, r] of SWINGS.slice(0, 4)) s = stepHead(s, pose(r), t).state;
  assert.equal(s.reversals.length, 2);
  s = stepHead(s, null, 9000).state;
  assert.equal(s.reversals.length, 0);
  assert.equal(s.dir, 1);
});
