import { test } from 'node:test';
import assert from 'node:assert/strict';
import { BODY_DEFAULTS, createBodyState, stepBody } from './body-signals.js';
import { toShelf } from './rules.js';

const SHELF = toShelf({ x1: 0.4, y1: 0.3, x2: 0.6, y2: 0.7 });

/** Standing pose: shoulders y 0.3, hips y 0.5, knees y 0.7 (hip-knee = torso). */
function pose({ hipX = 0.5, kneeY = 0.7, vis = 1 } = {}) {
  /** @type {{x: number, y: number, visibility: number}[]} */
  const lms = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, visibility: 1 }));
  lms[11] = { x: hipX - 0.05, y: 0.3, visibility: 1 };
  lms[12] = { x: hipX + 0.05, y: 0.3, visibility: 1 };
  lms[23] = { x: hipX - 0.04, y: 0.5, visibility: 1 };
  lms[24] = { x: hipX + 0.04, y: 0.5, visibility: 1 };
  lms[25] = { x: hipX - 0.04, y: kneeY, visibility: vis };
  lms[26] = { x: hipX + 0.04, y: kneeY, visibility: vis };
  return lms;
}

/** Runs frames every 100 ms and returns every signal with its time. */
function run(frames, shelf = SHELF) {
  let state = createBodyState();
  /** @type {{t: number, s: string}[]} */
  const out = [];
  frames.forEach((lms, i) => {
    const step = stepBody(state, lms, shelf, i * 100);
    state = step.state;
    for (const s of step.signals) out.push({ t: i * 100, s });
  });
  return out;
}

test('standing near the shelf for over 20 s fires shelf_loiter once', () => {
  const out = run(Array.from({ length: 260 }, () => pose()));
  assert.deepEqual(out, [{ t: 20_100, s: 'shelf_loiter' }]);
});

test('standing away from the shelf never loiters', () => {
  assert.deepEqual(run(Array.from({ length: 260 }, () => pose({ hipX: 0.9 }))), []);
});

test('the margin counts a person just beside the shelf', () => {
  assert.equal(run(Array.from({ length: 260 }, () => pose({ hipX: 0.68 }))).length, 1);
});

test('no shelf drawn means no loiter', () => {
  assert.deepEqual(run(Array.from({ length: 260 }, () => pose()), null), []);
});

test('a lost frame (no person) restarts the loiter timer', () => {
  const frames = Array.from({ length: 260 }, (_, i) => (i === 150 ? null : pose()));
  assert.deepEqual(run(frames), []);
});

test('crouching fires after the dwell, once per crouch', () => {
  const crouch = pose({ kneeY: 0.55 }); // hip-knee 0.05 <= 0.35 * 0.2
  const frames = [...Array(6).fill(crouch), pose(), ...Array(6).fill(crouch)];
  const out = run(frames, null);
  assert.deepEqual(out, [
    { t: 400, s: 'crouch' },
    { t: 1100, s: 'crouch' },
  ]);
});

test('a short dip below the dwell does not fire', () => {
  const frames = [...Array(4).fill(pose({ kneeY: 0.55 })), pose()];
  assert.deepEqual(run(frames, null), []);
});

test('hidden knees never count as a crouch', () => {
  assert.deepEqual(run(Array(10).fill(pose({ kneeY: 0.55, vis: 0.2 })), null), []);
});

test('the ratio is inclusive at the threshold', () => {
  const kneeY = 0.5 + BODY_DEFAULTS.crouchHipKneeRatio * 0.2;
  assert.equal(run(Array(6).fill(pose({ kneeY: kneeY - 1e-9 })), null).length, 1);
});
