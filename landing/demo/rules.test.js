// Run: node --test landing/demo/rules.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DEFAULTS, LM, bodyZones, classifyZone, createHandState, handPoint, inPolygon, stepHand, toShelf } from './rules.js';

/** Feed a list of [zone, durationMs] through the state machine at 50 ms steps; return event types. */
function run(steps, cfg = DEFAULTS) {
  let state = createHandState(0);
  let now = 0;
  const events = [];
  for (const [zone, ms] of steps) {
    for (let t = 0; t < ms; t += 50) {
      now += 50;
      const out = stepHand(state, zone, now, cfg);
      state = out.state;
      if (out.event) events.push(out.event.type === 'suspicious' ? `suspicious:${out.event.place}` : out.event.type);
    }
  }
  return events;
}

test('take from shelf then into pocket => suspicious', () => {
  assert.deepEqual(run([['shelf', 500], ['none', 300], ['pocket', 600]]), ['picked', 'suspicious:pocket']);
});

test('take from shelf then into bag or chest => suspicious', () => {
  assert.deepEqual(run([['shelf', 400], ['bag', 500]]), ['picked', 'suspicious:bag']);
  assert.deepEqual(run([['shelf', 400], ['chest', 500]]), ['picked', 'suspicious:chest']);
});

test('empty hand into pocket => normal hand_in_pocket only', () => {
  assert.deepEqual(run([['none', 500], ['pocket', 1500]]), ['hand_in_pocket']);
});

test('arm swing through pocket zone while holding is ignored', () => {
  const swing = [['none', 200], ['pocket', 150], ['none', 200], ['pocket', 150]];
  assert.deepEqual(run([['shelf', 400], ...swing, ...swing]), ['picked']);
});

test('quick touch of shelf is not a pick', () => {
  assert.deepEqual(run([['shelf', 200], ['none', 200], ['pocket', 800]]), ['hand_in_pocket']);
});

test('pick then put back, then pocket => normal', () => {
  assert.deepEqual(run([['shelf', 400], ['none', 500], ['shelf', 400], ['none', 300], ['pocket', 800]]), [
    'picked',
    'put_back',
    'hand_in_pocket',
  ]);
});

test('holding item too long => carried, then timeout, later pocket is normal', () => {
  assert.deepEqual(run([['shelf', 400], ['none', 9000], ['pocket', 800]]), ['picked', 'carried', 'hold_timeout', 'hand_in_pocket']);
});

test('item kept in plain view (hand or basket) => carried once, normal', () => {
  assert.deepEqual(run([['shelf', 400], ['none', 3000]]), ['picked', 'carried']);
});

test('carried is not reported before the carry dwell, nor while the hand is still at the shelf', () => {
  assert.deepEqual(run([['shelf', 400], ['none', 1500]]), ['picked']);
  assert.deepEqual(run([['shelf', 5000]]), ['picked']);
});

test('item carried in plain view and hidden later is still suspicious', () => {
  assert.deepEqual(run([['shelf', 400], ['none', 2500], ['bag', 600]]), ['picked', 'carried', 'suspicious:bag']);
});

test('suspicious reports how long after the pick the item was hidden', () => {
  let state = createHandState(0);
  let hidden = null;
  let now = 0;
  for (const [zone, ms] of [['shelf', 400], ['none', 300], ['pocket', 600]]) {
    for (let t = 0; t < ms; t += 50) {
      now += 50;
      const out = stepHand(state, zone, now);
      state = out.state;
      if (out.event?.type === 'suspicious') hidden = out.event;
    }
  }
  assert.ok(hidden && hidden.afterMs > 0 && hidden.afterMs < 2000);
});

test('a new pick forgets the previous carry', () => {
  assert.deepEqual(run([['shelf', 400], ['none', 2500], ['shelf', 400], ['none', 500], ['shelf', 400], ['none', 2500]]), [
    'picked', 'carried', 'put_back', 'picked', 'carried',
  ]);
});

test('suspicious fires once per concealment', () => {
  assert.deepEqual(run([['shelf', 400], ['pocket', 3000]]), ['picked', 'suspicious:pocket']);
});

test('one-frame loss of the hand does not reset the pocket dwell', () => {
  assert.deepEqual(run([['shelf', 400], ['pocket', 250], ['none', 100], ['pocket', 250]]), ['picked', 'suspicious:pocket']);
});

test('a long loss of the hand still resets the dwell', () => {
  assert.deepEqual(run([['shelf', 400], ['pocket', 250], ['none', 400], ['pocket', 250]]), ['picked']);
});

test('no normal pocket event right after an alert', () => {
  assert.deepEqual(run([['shelf', 400], ['pocket', 500], ['none', 300], ['pocket', 800]]), ['picked', 'suspicious:pocket']);
  assert.deepEqual(run([['shelf', 400], ['pocket', 500], ['none', 1500], ['pocket', 800]]), [
    'picked',
    'suspicious:pocket',
    'hand_in_pocket',
  ]);
});

/** Upright person: shoulders y=0.3, hips y=0.6, x 0.4..0.6. */
function person() {
  const lms = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }));
  lms[LM.L_SHOULDER] = { x: 0.6, y: 0.3, visibility: 1 };
  lms[LM.R_SHOULDER] = { x: 0.4, y: 0.3, visibility: 1 };
  lms[LM.L_HIP] = { x: 0.58, y: 0.6, visibility: 1 };
  lms[LM.R_HIP] = { x: 0.42, y: 0.6, visibility: 1 };
  return lms;
}

test('zones: hand at hip is pocket, mid-torso is chest, shelf wins', () => {
  const body = bodyZones(person());
  assert.ok(body);
  const shelf = toShelf({ x1: 0.7, y1: 0.2, x2: 0.95, y2: 0.5 });
  assert.equal(classifyZone({ x: 0.42, y: 0.63 }, body, shelf, []), 'pocket');
  assert.equal(classifyZone({ x: 0.5, y: 0.45 }, body, shelf, []), 'chest');
  assert.equal(classifyZone({ x: 0.8, y: 0.3 }, body, shelf, []), 'shelf');
  assert.equal(classifyZone({ x: 0.1, y: 0.9 }, body, shelf, []), 'none');
  assert.equal(classifyZone({ x: 0.1, y: 0.9 }, body, shelf, [{ x1: 0, y1: 0.8, x2: 0.2, y2: 1 }]), 'bag');
  assert.equal(classifyZone(null, body, shelf, []), 'none');
});

test('handPoint ignores low-visibility wrist', () => {
  const lms = person();
  lms[LM.L_WRIST] = { x: 0.5, y: 0.5, visibility: 0.2 };
  assert.equal(handPoint(lms, 'left'), null);
  lms[LM.L_WRIST].visibility = 0.9;
  assert.deepEqual(handPoint(lms, 'left'), { x: 0.5, y: 0.5 });
});

test('while holding, pocket wins over an overlapping shelf box', () => {
  const body = bodyZones(person());
  const shelf = toShelf({ x1: 0.3, y1: 0.2, x2: 0.95, y2: 0.8 }); // person stands in front of the shelf
  assert.equal(classifyZone({ x: 0.42, y: 0.63 }, body, shelf, [], false), 'shelf');
  assert.equal(classifyZone({ x: 0.42, y: 0.63 }, body, shelf, [], true), 'pocket');
  assert.equal(classifyZone({ x: 0.8, y: 0.3 }, body, shelf, [], true), 'shelf');
});

test('side view keeps a usable chest box', () => {
  const lms = person();
  for (const i of [LM.L_SHOULDER, LM.R_SHOULDER, LM.L_HIP, LM.R_HIP]) lms[i].x = 0.5;
  const body = bodyZones(lms);
  assert.ok(body);
  assert.ok(body.chest.x2 - body.chest.x1 >= 0.5 * 0.3 - 1e-9);
  assert.equal(classifyZone({ x: 0.55, y: 0.45 }, body, null, []), 'chest');
});

test('shelf outline: only the drawn shape counts, not its bounding box', () => {
  // L-shaped shelf: the top-right corner of its box is outside the outline.
  const shelf = [{ x: 0.5, y: 0.1 }, { x: 0.7, y: 0.1 }, { x: 0.7, y: 0.4 }, { x: 0.95, y: 0.4 }, { x: 0.95, y: 0.6 }, { x: 0.5, y: 0.6 }];
  assert.equal(inPolygon({ x: 0.6, y: 0.2 }, shelf), true);
  assert.equal(inPolygon({ x: 0.85, y: 0.5 }, shelf), true);
  assert.equal(inPolygon({ x: 0.85, y: 0.2 }, shelf), false);
  assert.equal(classifyZone({ x: 0.85, y: 0.2 }, null, shelf, []), 'none');
  assert.equal(classifyZone({ x: 0.85, y: 0.5 }, null, shelf, []), 'shelf');
});

test('toShelf keeps outlines, turns old rectangles into 4 corners, rejects junk', () => {
  assert.deepEqual(toShelf({ x1: 0.1, y1: 0.2, x2: 0.3, y2: 0.4 }), [
    { x: 0.1, y: 0.2 }, { x: 0.3, y: 0.2 }, { x: 0.3, y: 0.4 }, { x: 0.1, y: 0.4 },
  ]);
  assert.deepEqual(toShelf([{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 0, y: 1 }]), [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 0, y: 1 }]);
  assert.equal(toShelf([{ x: 0, y: 0 }, { x: 1, y: 0 }]), null);
  assert.equal(toShelf([{ x: 0, y: 0 }, { x: 1, y: 'a' }, { x: 0, y: 1 }]), null);
  assert.equal(toShelf({ x1: 0 }), null);
  assert.equal(toShelf(null), null);
});
