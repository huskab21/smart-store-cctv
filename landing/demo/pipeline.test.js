// Run: node --test landing/demo/*.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { LM, toShelf } from './rules.js';
import { createTracker, packLandmarks, stepFrame, unpackLandmarks } from './pipeline.js';

/** A standing person facing the camera, right wrist at the given point. @param {number} hx @param {number} hy */
function person(hx, hy, shiftX = 0) {
  const lms = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }));
  lms[LM.L_SHOULDER] = { x: 0.6 + shiftX, y: 0.3, visibility: 1 };
  lms[LM.R_SHOULDER] = { x: 0.4 + shiftX, y: 0.3, visibility: 1 };
  lms[LM.L_HIP] = { x: 0.58 + shiftX, y: 0.6, visibility: 1 };
  lms[LM.R_HIP] = { x: 0.42 + shiftX, y: 0.6, visibility: 1 };
  lms[LM.R_WRIST] = { x: hx, y: hy, visibility: 1 };
  return lms;
}

const SHELF = [toShelf({ x1: 0.7, y1: 0.2, x2: 0.95, y2: 0.5 })];
const AT_SHELF = [0.8, 0.3];
const AWAY = [0.2, 0.2];
const IN_POCKET = [0.42, 0.63];

/** @param {[number[], number][]} steps [hand point, duration ms] at 50 ms frames @returns {string[]} */
function runFrames(steps, packed = false) {
  let tracker = createTracker(0);
  let now = 0;
  const out = [];
  for (const [[x, y], ms] of steps) {
    for (let t = 0; t < ms; t += 50) {
      now += 50;
      const lms = packed ? unpackLandmarks(packLandmarks(person(x, y))) : person(x, y);
      const step = stepFrame(tracker, lms, SHELF, [], now);
      tracker = step.tracker;
      for (const { side, event } of step.events) out.push(`${side}:${event.type}`);
    }
  }
  return out;
}

test('pack/unpack keeps landmarks 11..26 to 3 decimals', () => {
  const lms = person(0.12345, 0.6789);
  const back = unpackLandmarks(packLandmarks(lms));
  assert.equal(back.length, 33);
  assert.deepEqual(back[LM.R_WRIST], { x: 0.123, y: 0.679, visibility: 1 });
  assert.deepEqual(back[LM.L_SHOULDER], lms[LM.L_SHOULDER]);
  assert.equal(back[0].visibility, 0);
});

test('stepFrame: shelf -> pocket fires suspicious for the right hand', () => {
  assert.deepEqual(runFrames([[AT_SHELF, 500], [AWAY, 300], [IN_POCKET, 600]]), ['right:picked', 'right:suspicious']);
});

test('stepFrame gives the same events on packed (recorded) landmarks', () => {
  const steps = /** @type {[number[], number][]} */ ([[AT_SHELF, 500], [AWAY, 300], [IN_POCKET, 600]]);
  assert.deepEqual(runFrames(steps, true), runFrames(steps));
});

test('stepFrame resets hands when a different person appears', () => {
  let tracker = createTracker(0);
  let now = 0;
  for (let i = 0; i < 10; i += 1) tracker = stepFrame(tracker, person(...AT_SHELF), SHELF, [], (now += 50)).tracker;
  assert.equal(tracker.hands.right.phase, 'holding');
  tracker = stepFrame(tracker, person(...AWAY, -0.35), SHELF, [], (now += 50)).tracker;
  assert.equal(tracker.hands.right.phase, 'idle');
});
