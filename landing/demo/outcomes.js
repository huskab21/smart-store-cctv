// What happened to an item after a person took it from the shelf. Two classes, as the store sees it:
//   visible - the item stays in plain view (in the hand, in a basket, carried): NORMAL
//   hidden  - the item goes into a pocket, under clothes or into a bag, out of sight: SUSPICIOUS
// A third bucket counts items put back on the shelf. Pure: no DOM.

/** @typedef {import('./rules.js').RuleEvent} RuleEvent @typedef {'visible'|'hidden'|'returned'} Outcome */
/** @typedef {{picked: number, visible: number, hidden: number, returned: number}} Tally */

/** @param {RuleEvent} event @returns {Outcome | null} null for events that are not an outcome */
export function outcomeOf(event) {
  if (event.type === 'carried') return 'visible';
  if (event.type === 'suspicious') return 'hidden';
  if (event.type === 'put_back') return 'returned';
  return null;
}

/** @returns {Tally} */
export function createTally() {
  return { picked: 0, visible: 0, hidden: 0, returned: 0 };
}

/** Counts one rule event. Returns a new tally. @param {Tally} tally @param {RuleEvent} event @returns {Tally} */
export function addEvent(tally, event) {
  if (event.type === 'picked') return { ...tally, picked: tally.picked + 1 };
  const outcome = outcomeOf(event);
  return outcome ? { ...tally, [outcome]: tally[outcome] + 1 } : tally;
}

/** Share of resolved picks that were hidden, or null before any pick was resolved. @param {Tally} tally */
export function hiddenShare(tally) {
  const done = tally.visible + tally.hidden + tally.returned;
  return done === 0 ? null : tally.hidden / done;
}

/** @param {Record<string, unknown>[]} events @returns {Tally} replay tool helper: count recorded events by type */
export function tallyEvents(events) {
  return events.reduce(
    (t, e) => addEvent(t, /** @type {RuleEvent} */ (e.type === 'suspicious' ? { type: 'suspicious', place: /** @type {never} */ (e.place), afterMs: 0 } : { type: /** @type {never} */ (e.type) })),
    createTally(),
  );
}
