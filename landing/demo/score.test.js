import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createScore, signalFromEvent, stepScore } from './score.js';

test('reach + conceal (1 + 3) reaches the threshold and alerts once', () => {
  let s = createScore();
  let out = stepScore(s, ['shelf_reach'], 1000);
  assert.equal(out.alert, null);
  out = stepScore(out.state, ['shelf_to_conceal'], 2000);
  assert.deepEqual(out.alert, { score: 4, signals: ['shelf_reach', 'shelf_to_conceal'] });
  out = stepScore(out.state, [], 2100);
  assert.equal(out.alert, null, 'cooldown blocks a repeat alert');
});

test('points expire after the 30 s window', () => {
  let out = stepScore(createScore(), ['shelf_reach'], 0);
  out = stepScore(out.state, ['shelf_to_conceal'], 31_000);
  assert.equal(out.score, 3);
  assert.equal(out.alert, null);
});

test('the same signal adds points at most once per 10 s', () => {
  let out = stepScore(createScore(), ['crouch'], 0);
  for (let t = 100; t < 5000; t += 100) out = stepScore(out.state, ['crouch'], t);
  assert.equal(out.score, 1);
  out = stepScore(out.state, ['crouch'], 10_000);
  assert.equal(out.score, 2);
});

test('a conceal alone is below the threshold', () => {
  assert.equal(stepScore(createScore(), ['shelf_to_conceal'], 0).alert, null);
});

test('alerts again after the cooldown ends', () => {
  let out = stepScore(createScore(), ['shelf_reach', 'shelf_to_conceal'], 0);
  assert.ok(out.alert);
  out = stepScore(out.state, ['crouch'], 20_000);
  assert.ok(out.alert, 'window still holds 5 points and cooldown is over');
});

test('hand events map to signals', () => {
  assert.equal(signalFromEvent({ type: 'picked' }), 'shelf_reach');
  assert.equal(signalFromEvent({ type: 'suspicious', place: 'bag' }), 'shelf_to_conceal');
  assert.equal(signalFromEvent({ type: 'put_back' }), null);
});

test('a model hit beside a drawn shelf is 3 points: it needs a reach or another sign to alert', () => {
  let out = stepScore(createScore(), ['model_conceal'], 0);
  assert.equal(out.score, 3);
  assert.equal(out.alert, null);
  out = stepScore(out.state, ['shelf_reach'], 500);
  assert.deepEqual(out.alert, { score: 4, signals: ['model_conceal', 'shelf_reach'] });
});

test('a model hit with no shelf drawn alerts on its own', () => {
  const out = stepScore(createScore(), ['model_alone'], 0);
  assert.deepEqual(out.alert, { score: 4, signals: ['model_alone'] });
});
