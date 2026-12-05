// Scores replayed alerts against human marks (taps on «Тэмдэглэх» while recording staged events).

/**
 * @typedef {{beforeMs: number, afterMs: number}} Window
 * @typedef {{marks: number, alerts: number, hits: number, misses: number, falseAlarms: number,
 *            recall: number | null, falsePerHour: number | null}} Score
 */

/** A person taps late or early; an alert this far before or after a mark counts as that mark. */
export const MARK_WINDOW = /** @type {Window} */ ({ beforeMs: 3000, afterMs: 3000 });

/**
 * Greedy one-to-one match in time order: each mark takes the earliest unused alert inside its window.
 * @param {number[]} alertTimes ms @param {number[]} markTimes ms @param {number} lengthMs recording length
 * @param {Window} [window]
 * @returns {Score}
 */
export function scoreAlerts(alertTimes, markTimes, lengthMs, window = MARK_WINDOW) {
  const alerts = [...alertTimes].sort((a, b) => a - b);
  const marks = [...markTimes].sort((a, b) => a - b);
  const used = new Set();
  let hits = 0;
  for (const m of marks) {
    const i = alerts.findIndex((t, k) => !used.has(k) && t >= m - window.beforeMs && t <= m + window.afterMs);
    if (i < 0) continue;
    used.add(i);
    hits += 1;
  }
  const falseAlarms = alerts.length - hits;
  const hours = lengthMs / 3_600_000;
  return {
    marks: marks.length,
    alerts: alerts.length,
    hits,
    misses: marks.length - hits,
    falseAlarms,
    recall: marks.length > 0 ? hits / marks.length : null,
    falsePerHour: hours > 0 ? falseAlarms / hours : null,
  };
}
