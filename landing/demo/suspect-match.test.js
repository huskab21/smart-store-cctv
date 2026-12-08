import { test } from 'node:test';
import assert from 'node:assert/strict';
import { bestMatch, forgetGone, headBox, hitText, torsoBox } from './suspect-match.js';

const f = (/** @type {number[]} */ v) => Float32Array.from(v);

test('face match wins even when the clothes changed', () => {
  const suspects = [{ name: 'A', face: f([0, 0]), clothes: f([1, 0]) }];
  const hit = bestMatch(suspects, f([0.3, 0]), f([0, 1]));
  assert.equal(hit?.name, 'A');
  assert.equal(hit?.clothes, 0);
});

test('clothes alone match when the face is hidden', () => {
  const suspects = [{ name: 'A', face: f([0, 0]), clothes: f([1, 0]) }];
  const hit = bestMatch(suspects, null, f([1, 0.1]));
  assert.equal(hit?.name, 'A');
  assert.equal(hit?.face, null);
});

test('no match for a different face and different clothes', () => {
  const suspects = [{ name: 'A', face: f([0, 0]), clothes: f([1, 0]) }];
  assert.equal(bestMatch(suspects, f([1, 1]), f([0, 1])), null);
});

test('picks the closer of two suspects', () => {
  const suspects = [
    { name: 'A', face: f([0.4, 0]), clothes: null },
    { name: 'B', face: f([0.1, 0]), clothes: null },
  ];
  assert.equal(bestMatch(suspects, f([0, 0]), null)?.name, 'B');
});

test('crop boxes need enough visible landmarks', () => {
  const lms = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, visibility: 0 }));
  assert.equal(headBox(lms), null);
  assert.equal(torsoBox(lms), null);
  [[11, 0.4, 0.4], [12, 0.6, 0.4], [23, 0.42, 0.7], [24, 0.58, 0.7]].forEach(([i, x, y]) => (lms[i] = { x, y, visibility: 1 }));
  assert.deepEqual(torsoBox(lms), { x1: 0.4, y1: 0.4, x2: 0.6, y2: 0.7 });
});

test('hit text shows both scores', () => {
  assert.equal(hitText({ name: 'Сэжигтэн 1', face: 0.62, clothes: null }), 'Сэжигтэн 1 танигдлаа · царай 62% · хувцас харагдахгүй');
});

test('forgets people who left, so a reused track id alerts again', () => {
  const reported = new Set(['1:Сэжигтэн 1', '2:Сэжигтэн 1']);
  const tried = new Map([[1, 0], [2, 0]]);
  forgetGone(reported, [2]);
  forgetGone(tried, [2]);
  assert.deepEqual([...reported], ['2:Сэжигтэн 1']);
  assert.deepEqual([...tried.keys()], [2]);
});
