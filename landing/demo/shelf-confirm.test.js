// Run: node --test landing/demo/*.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createConfirm, isShelfClear, stepConfirm } from './shelf-confirm.js';
import { toShelf } from './rules.js';

const W = 40;
const H = 30;
const SHELF = [toShelf({ x1: 0.5, y1: 0, x2: 1, y2: 0.5 })];
const SUSPECT = { side: /** @type {const} */ ('right'), place: /** @type {const} */ ('pocket') };

/** @param {(x: number, y: number) => number} pixel @returns {import('../shelf/shelf-diff.js').Gray} */
function image(pixel) {
  const data = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) data[y * W + x] = pixel(x, y);
  return { width: W, height: H, data };
}

const boxes = (/** @type {number} */ x, /** @type {number} */ y) => ((Math.floor(x / 4) + Math.floor(y / 4)) % 2 ? 180 : 60);
const full = image(boxes);
// One item (4×4 px block) gone from the shelf: 16 of 300 shelf pixels, about 5%.
const oneGone = image((x, y) => (x >= 24 && x < 28 && y >= 4 && y < 8 ? 120 : boxes(x, y)));

/** Body points 11..26 at one spot. @param {number} x @param {number} y */
function personAt(x, y) {
  return Array.from({ length: 33 }, (_, i) => (i >= 11 && i <= 26 ? { x, y, visibility: 1 } : { x: 0, y: 0, visibility: 0 }));
}
const AT_SHELF = personAt(0.7, 0.3);
const AWAY = personAt(0.1, 0.8);

/**
 * Runs frames and returns the results that came out.
 * @param {Array<{t: number, lms: ReturnType<typeof personAt> | null, frame: import('../shelf/shelf-diff.js').Gray, suspect?: boolean, isHolding?: boolean}>} frames
 */
function run(frames) {
  let state = createConfirm();
  const results = [];
  for (const f of frames) {
    const input = { now: f.t, people: f.lms ? [f.lms] : [], shelves: SHELF, isHolding: f.isHolding ?? false, suspect: f.suspect ? SUSPECT : null };
    const out = stepConfirm(state, input, () => f.frame);
    state = out.state;
    if (out.result) results.push(out.result);
  }
  return { state, results };
}

test('a person in front of the shelf blocks it, one far away does not', () => {
  assert.equal(isShelfClear([AT_SHELF], SHELF), false);
  assert.equal(isShelfClear([AWAY, AWAY], SHELF), true);
  assert.equal(isShelfClear([], SHELF), true);
  assert.equal(isShelfClear([AWAY, AT_SHELF], SHELF), false);
});

test('item gone from the shelf confirms the event', () => {
  const { results } = run([
    { t: 0, lms: null, frame: full },
    { t: 700, lms: null, frame: full }, // clear-shelf snapshot taken
    { t: 1000, lms: AT_SHELF, frame: oneGone, isHolding: true },
    { t: 2000, lms: AWAY, frame: oneGone, suspect: true },
    { t: 2700, lms: AWAY, frame: oneGone },
  ]);
  assert.equal(results.length, 1);
  assert.equal(results[0].verdict, 'confirmed');
  assert.ok(results[0].changed > 0.02);
});

test('unchanged shelf does not confirm the event', () => {
  const { results } = run([
    { t: 700, lms: null, frame: full },
    { t: 1400, lms: null, frame: full },
    { t: 2000, lms: AWAY, frame: full, suspect: true },
    { t: 2700, lms: AWAY, frame: full },
  ]);
  assert.deepEqual(results.map((r) => r.verdict), ['not_confirmed']);
});

test('person never leaves the shelf: unknown after the timeout', () => {
  const { results } = run([
    { t: 0, lms: null, frame: full },
    { t: 700, lms: null, frame: full },
    { t: 1000, lms: AT_SHELF, frame: full, suspect: true },
    { t: 10_000, lms: AT_SHELF, frame: full },
    { t: 16_100, lms: AT_SHELF, frame: full },
  ]);
  assert.deepEqual(results.map((r) => r.verdict), ['unknown']);
});

test('no snapshot is taken while the person stands at the shelf or holds an item', () => {
  const blocked = run([
    { t: 0, lms: AT_SHELF, frame: full },
    { t: 5000, lms: AT_SHELF, frame: full },
  ]);
  assert.equal(blocked.state.ref, null);
  const holding = run([
    { t: 0, lms: AWAY, frame: full, isHolding: true },
    { t: 5000, lms: AWAY, frame: full, isHolding: true },
  ]);
  assert.equal(holding.state.ref, null);
});

test('no snapshot yet: a suspicious event gives no result', () => {
  const { results } = run([{ t: 0, lms: AWAY, frame: full, suspect: true }, { t: 1000, lms: AWAY, frame: full }]);
  assert.equal(results.length, 0);
});
