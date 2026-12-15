// Run: node --test landing/demo/*.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { compileModel, predictProba, suspicion } from './action-model.js';
import { EXPECT, loadModel } from './action-watch.js';
import { FIXTURE, assertClose } from './action-fixture.test-helper.js';

const SMALL = { featuresVersion: 2, featureCount: 3, window: 15, step: 2 };

/** A one-tree model: suspicious when feature 1 is 0.5 or more. @param {Record<string, unknown>} [changes] */
function tiny(changes = {}) {
  return {
    format: 'smartstore-action-trees',
    version: 1,
    classes: ['normal', 'suspicious'],
    objective: 'binary:logistic',
    base: [0],
    features: { version: 2, count: 3, window: 15, step: 2 },
    trees: [{ g: 0, f: [1, -1, -1], t: [0.5, -2, 2], l: [1, 0, 0], r: [2, 0, 0] }],
    ...changes,
  };
}

test('fixture model gives the same chances as XGBoost', () => {
  const model = loadModel(FIXTURE.model);
  for (const c of FIXTURE.windows) {
    if (c.features && c.probs) assertClose(predictProba(model, c.features), c.probs, 1e-6, c.name);
  }
});

test('a tree walks left below its threshold', () => {
  const model = compileModel(tiny(), SMALL);
  assertClose(predictProba(model, [0, 0.49, 0]), [1 - 1 / (1 + Math.exp(2)), 1 / (1 + Math.exp(2))], 1e-12);
  assertClose(predictProba(model, [0, 0.5, 0]), [1 / (1 + Math.exp(2)), 1 - 1 / (1 + Math.exp(2))], 1e-12);
  assert.equal(suspicion(model, [0, 0.9, 0]).place, null); // two classes: the place comes from the body zones
});

test('thresholds are compared as 32-bit floats, like XGBoost', () => {
  const model = compileModel(tiny({ trees: [{ g: 0, f: [1, -1, -1], t: [0.1, -2, 2], l: [1, 0, 0], r: [2, 0, 0] }] }), SMALL);
  // 0.1 as a double is below 0.1 as a float; as floats they are equal, so the walk goes right.
  assert.ok(predictProba(model, [0, 0.1, 0])[1] > 0.5);
});

test('a model with several hiding classes names the place', () => {
  const spec = tiny({ classes: ['normal', 'pocket', 'chest'], objective: 'multi:softprob', base: [0, 0, 0], trees: [{ g: 2, f: [-1], t: [3], l: [0], r: [0] }] });
  const verdict = suspicion(compileModel(spec, SMALL), [0, 0, 0]);
  assert.equal(verdict.place, 'chest');
  assert.ok(Math.abs(verdict.prob - (1 - 1 / (2 + Math.exp(3)))) < 1e-12);
});

test('bad model files are refused', () => {
  const looping = [{ g: 0, f: [1, -1], t: [0.5, 1], l: [0, 0], r: [1, 0] }]; // a child that is its own parent
  const bad = [
    null,
    tiny({ format: 'something else' }),
    tiny({ version: 2 }),
    tiny({ trees: [] }),
    tiny({ trees: looping }),
    tiny({ classes: ['a', 'b'] }),
    tiny({ base: [0, 0] }),
    tiny({ trees: [{ g: 0, f: [7, -1, -1], t: [0.5, 0, 0], l: [1, 0, 0], r: [2, 0, 0] }] }), // feature 7 of 3
    tiny({ trees: [{ g: 3, f: [-1], t: [1], l: [0], r: [0] }] }),
    tiny({ selftest: { x: [0, 0, 0], p: [0.5, 0.5] } }),
  ];
  for (const spec of bad) assert.throws(() => compileModel(spec, SMALL));
  assert.throws(() => compileModel(tiny(), EXPECT), /other features/); // trained on 3 features, the page computes more
});

test('alert settings come from the file, with safe defaults', () => {
  assert.deepEqual(compileModel(tiny(), SMALL).alert, { window: 15, step: 2, hits: 3, minProb: 0.8, cooldownMs: 5000 });
  const set = compileModel(tiny({ alert: { minProb: 0.6, hits: 2, cooldownS: 1 } }), SMALL).alert;
  assert.deepEqual([set.minProb, set.hits, set.cooldownMs], [0.6, 2, 1000]);
  assert.equal(compileModel(tiny({ alert: { minProb: 7, hits: -1 } }), SMALL).alert.minProb, 0.8);
  // this page reads poses from the whole frame: its own bar wins over the file's general one
  assert.equal(compileModel(tiny({ alert: { minProb: 0.83, minProbFor: { frame: 0.7, boxes: 0.83 } } }), SMALL).alert.minProb, 0.7);
  assert.equal(compileModel(tiny({ alert: { minProb: 0.83, minProbFor: { boxes: 0.9 } } }), SMALL).alert.minProb, 0.83);
  assert.equal(compileModel(tiny({ alert: { minProb: 0.83, minProbFor: { frame: 'low' } } }), SMALL).alert.minProb, 0.83);
});

test('the shipped action-model.json fits this page', { skip: !existsSync(new URL('./action-model.json', import.meta.url)) }, () => {
  const model = loadModel(JSON.parse(readFileSync(new URL('./action-model.json', import.meta.url), 'utf8'))); // runs its self-test
  assert.ok(model.classes.includes('normal'));
  assert.ok(model.alert.minProb > 0.5 && model.alert.minProb < 1);
});
