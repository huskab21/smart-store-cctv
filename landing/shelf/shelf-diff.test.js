import { test } from 'node:test';
import assert from 'node:assert/strict';
import { checkZone, changedShare, edgeDensity, toGray } from './shelf-diff.js';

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
