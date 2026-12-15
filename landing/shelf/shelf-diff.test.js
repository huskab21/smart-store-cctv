import { test } from 'node:test';
import assert from 'node:assert/strict';
import { checkZone, changedShare, edgeDensity, fillShare, lowStreaks, toGray } from './shelf-diff.js';
import { polygonBox } from '../demo/rules.js';

const W = 40;
const H = 30;
const WHOLE = { x1: 0, y1: 0, x2: 1, y2: 1 };
const LEFT = { x1: 0, y1: 0, x2: 0.5, y2: 1 };
const RIGHT = { x1: 0.5, y1: 0, x2: 1, y2: 1 };

/** @param {(x: number, y: number) => number} pixel @returns {import('./shelf-diff.js').Gray} */
function image(pixel) {
  const data = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) data[y * W + x] = pixel(x, y);
  return { width: W, height: H, data };
}

/** Stocked shelf: 4-px product boxes in alternating shades. */
const boxes = (x, y) => ((Math.floor(x / 4) + Math.floor(y / 4)) % 2 ? 180 : 60);
const full = image(boxes);
const empty = image(() => 120);

test('toGray uses luma weights', () => {
  const g = toGray(new Uint8ClampedArray([255, 0, 0, 255, 0, 255, 0, 255]), 2, 1);
  assert.deepEqual([...g.data], [76, 150]);
});

test('the same shelf is ok', () => {
  assert.equal(checkZone(full, full, WHOLE).status, 'ok');
});

test('a brighter light alone is still ok', () => {
  const brighter = image((x, y) => boxes(x, y) + 40);
  assert.equal(changedShare(full, brighter, WHOLE), 0);
  assert.equal(checkZone(full, brighter, WHOLE).status, 'ok');
});

test('an emptied shelf is maybe_empty', () => {
  const out = checkZone(full, empty, WHOLE);
  assert.equal(out.status, 'maybe_empty');
  assert.equal(out.curEdges, 0);
});

test('only the emptied half is flagged', () => {
  const halfEmpty = image((x, y) => (x < W / 2 ? boxes(x, y) : 120));
  assert.equal(checkZone(full, halfEmpty, LEFT).status, 'ok');
  assert.equal(checkZone(full, halfEmpty, RIGHT).status, 'maybe_empty');
});

test('products moved around (same amount) is changed, not empty', () => {
  const shifted = image((x, y) => boxes(x + 4, y));
  assert.equal(checkZone(full, shifted, WHOLE).status, 'changed');
});

test('a plain reference zone cannot be judged', () => {
  assert.equal(checkZone(empty, full, WHOLE).status, 'unknown');
  assert.equal(edgeDensity(empty, WHOLE), 0);
});

test('different image sizes or a tiny zone give unknown', () => {
  const small = { width: 10, height: 10, data: new Uint8Array(100) };
  assert.equal(checkZone(full, small, WHOLE).status, 'unknown');
  assert.equal(checkZone(full, full, { x1: 0.5, y1: 0.5, x2: 0.51, y2: 0.51 }).status, 'unknown');
});

test('changedShare with an outline ignores changes outside it', () => {
  // Right half changed; the outline is a triangle over the left half only.
  const rightChanged = image((x, y) => (x >= W / 2 ? 255 - boxes(x, y) : boxes(x, y)));
  const leftTriangle = [{ x: 0, y: 0 }, { x: 0.5, y: 0 }, { x: 0, y: 1 }];
  assert.ok(changedShare(full, rightChanged, WHOLE) > 0.3);
  assert.equal(changedShare(full, rightChanged, WHOLE, undefined, leftTriangle), 0);
});

test('a hand-drawn outline sees only its own shelf', () => {
  // Right half emptied; the outline is a triangle over the left half, its box covers the whole picture.
  const halfEmpty = image((x, y) => (x < W / 2 ? boxes(x, y) : 120));
  const leftTriangle = [{ x: 0, y: 0 }, { x: 0.5, y: 0 }, { x: 0, y: 1 }];
  assert.equal(checkZone(full, halfEmpty, WHOLE).status, 'changed'); // the box sees the emptied half
  assert.equal(checkZone(full, halfEmpty, polygonBox(leftTriangle), undefined, leftTriangle).status, 'ok');
  assert.equal(checkZone(full, full, WHOLE, undefined, [{ x: 0.1, y: 0.1 }, { x: 0.11, y: 0.1 }, { x: 0.1, y: 0.11 }]).status, 'unknown');
});

test('fill level follows how much of the shelf is left', () => {
  const upTo = (/** @type {number} */ share) => image((x, y) => (x < W * share ? boxes(x, y) : 120));
  assert.equal(fillShare(full, full, WHOLE), 1);
  assert.equal(fillShare(full, empty, WHOLE), 0);
  const quarter = checkZone(full, upTo(0.25), WHOLE);
  assert.equal(quarter.status, 'low');
  assert.ok(Math.abs(quarter.fill - 0.25) < 0.05, `fill ${quarter.fill}`);
  const most = checkZone(full, upTo(0.75), WHOLE);
  assert.equal(most.status, 'changed'); // some taken, not running low yet
  assert.ok(Math.abs(most.fill - 0.75) < 0.05, `fill ${most.fill}`);
});

test('a busy column does not hide an empty one', () => {
  // Left half emptied, right half has twice the edges (1-px stripes) of the reference.
  const busy = image((x, y) => (x < W / 2 ? 120 : x % 2 ? 200 : 40));
  assert.ok(edgeDensity(busy, WHOLE) > edgeDensity(full, WHOLE) * 0.9); // whole-zone density alone looks full
  assert.ok(fillShare(full, busy, WHOLE) <= 0.55);
});

test('low streaks count repeats and reset on a good check', () => {
  const low = checkZone(full, empty, WHOLE);
  const ok = checkZone(full, full, WHOLE);
  assert.deepEqual(lowStreaks([], [low, ok, null]), [1, 0, 0]);
  assert.deepEqual(lowStreaks([1, 0, 0], [low, low, ok]), [2, 1, 0]);
});

test('dimmer light does not make a full shelf look empty', () => {
  const soft = (/** @type {number} */ x, /** @type {number} */ y) => ((Math.floor(x / 4) + Math.floor(y / 4)) % 2 ? 150 : 100);
  const ref = image(soft);
  const dim = image((x, y) => Math.round(soft(x, y) * 0.6)); // steps of 50 become 30, under the plain threshold of 40
  assert.ok(edgeDensity(dim, WHOLE) < edgeDensity(ref, WHOLE) / 3); // with the plain threshold most edges vanish
  assert.equal(checkZone(ref, dim, WHOLE).status, 'ok');
  assert.equal(checkZone(ref, image(() => 75), WHOLE).status, 'maybe_empty'); // dim and emptied is still empty
});

// Shared with services/vision/test_shelf.py: both sides must give these numbers.
// Rewrite after changing shelf-diff.js: SHELF_FIXTURE_WRITE=1 node --test landing/shelf/shelf-diff.test.js
const FIXTURE = new URL('./shelf-fixture.json', import.meta.url);

/** Same textured shelves every run: a tiny linear congruential generator. */
function fixtureCases() {
  let seed = 7;
  const rand = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
  const noisy = image((x, y) => Math.min(255, boxes(x, y) + Math.floor(rand() * 30)));
  const rects = [WHOLE, LEFT, RIGHT, { x1: 0.13, y1: 0.21, x2: 0.87, y2: 0.66 }];
  // Hand-drawn shelves: a triangle and a concave L, as the setup page saves them.
  const outlines = [
    [{ x: 0.05, y: 0.1 }, { x: 0.9, y: 0.2 }, { x: 0.3, y: 0.95 }],
    [{ x: 0.1, y: 0.1 }, { x: 0.8, y: 0.1 }, { x: 0.8, y: 0.4 }, { x: 0.4, y: 0.4 }, { x: 0.4, y: 0.9 }, { x: 0.1, y: 0.9 }],
  ];
  const zones = [...rects.map((rect) => ({ rect })), ...outlines.map((outline) => ({ rect: polygonBox(outline), outline }))];
  const currents = {
    same: noisy,
    dim: image((x, y) => Math.round(noisy.data[y * W + x] * 0.55)),
    halfEmpty: image((x, y) => (x < W * 0.6 ? noisy.data[y * W + x] : 118 + Math.floor(rand() * 6))),
    shifted: image((x, y) => noisy.data[y * W + ((x + 3) % W)]),
  };
  const cases = Object.entries(currents).map(([name, cur]) => ({
    name,
    cur: [...cur.data],
    results: zones.map((z) => ({ ...z, ...checkZone(noisy, cur, z.rect, undefined, z.outline ?? null) })),
  }));
  return { width: W, height: H, ref: [...noisy.data], cases };
}

test('shelf-fixture.json matches this code', async () => {
  const { readFile, writeFile } = await import('node:fs/promises');
  const fresh = fixtureCases();
  if (process.env.SHELF_FIXTURE_WRITE) await writeFile(FIXTURE, JSON.stringify(fresh) + '\n');
  const saved = JSON.parse(await readFile(FIXTURE, 'utf8'));
  assert.deepEqual(saved, JSON.parse(JSON.stringify(fresh)));
});
