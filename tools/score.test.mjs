import { test } from 'node:test';
import assert from 'node:assert/strict';
import { scoreAlerts } from './score.mjs';

const HOUR = 3_600_000;

test('alert inside the window counts as a hit', () => {
  const s = scoreAlerts([10_500], [10_000], HOUR);
  assert.equal(s.hits, 1);
  assert.equal(s.falseAlarms, 0);
  assert.equal(s.recall, 1);
});

test('late tap still matches an earlier alert', () => {
  assert.equal(scoreAlerts([8_000], [10_500], HOUR).hits, 1);
});

test('alert outside the window is a false alarm and the mark a miss', () => {
  const s = scoreAlerts([20_000], [10_000], HOUR);
  assert.deepEqual([s.hits, s.misses, s.falseAlarms, s.falsePerHour], [0, 1, 1, 1]);
});

test('one alert cannot cover two marks', () => {
  const s = scoreAlerts([10_000], [9_000, 11_000], HOUR);
  assert.equal(s.hits, 1);
  assert.equal(s.misses, 1);
});

test('unsorted input and no marks', () => {
  const s = scoreAlerts([5_000, 1_000], [], HOUR / 2);
  assert.equal(s.recall, null);
  assert.equal(s.falsePerHour, 4);
});

test('empty recording has no rates', () => {
  assert.equal(scoreAlerts([], [], 0).falsePerHour, null);
});
