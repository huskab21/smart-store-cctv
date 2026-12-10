// Run: node --test landing/demo/outcomes.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addEvent, createTally, hiddenShare, outcomeOf, tallyEvents } from './outcomes.js';

test('carried is visible, suspicious is hidden, put_back is returned, the rest is not an outcome', () => {
  assert.equal(outcomeOf({ type: 'carried' }), 'visible');
  assert.equal(outcomeOf({ type: 'suspicious', place: 'pocket', afterMs: 900 }), 'hidden');
  assert.equal(outcomeOf({ type: 'put_back' }), 'returned');
  for (const type of /** @type {const} */ (['picked', 'hold_timeout', 'hand_in_pocket'])) assert.equal(outcomeOf({ type }), null);
});

test('tally counts picks and each outcome without mutating the old tally', () => {
  const start = createTally();
  let t = start;
  for (const e of /** @type {import('./rules.js').RuleEvent[]} */ ([
    { type: 'picked' }, { type: 'carried' }, { type: 'picked' }, { type: 'suspicious', place: 'bag', afterMs: 500 },
    { type: 'picked' }, { type: 'put_back' }, { type: 'hand_in_pocket' },
  ])) t = addEvent(t, e);
  assert.deepEqual(t, { picked: 3, visible: 1, hidden: 1, returned: 1 });
  assert.deepEqual(start, { picked: 0, visible: 0, hidden: 0, returned: 0 });
});

test('hiddenShare is null before any outcome and a share after', () => {
  assert.equal(hiddenShare(createTally()), null);
  assert.equal(hiddenShare({ picked: 4, visible: 2, hidden: 1, returned: 1 }), 0.25);
});

test('tallyEvents counts recorded events by type', () => {
  const t = tallyEvents([{ type: 'picked' }, { type: 'suspicious', place: 'chest' }, { type: 'carried' }]);
  assert.deepEqual(t, { picked: 1, visible: 1, hidden: 1, returned: 0 });
});
