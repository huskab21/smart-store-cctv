// Live suspicion score badge on the video (top right) and the Mongolian text for score alerts.

/** @typedef {import('./score.js').Signal} Signal @typedef {import('./score.js').ScoreAlert} ScoreAlert */

/** @type {Record<Signal, string>} */
const SIGNAL_TEXT = {
  shelf_reach: 'тавиураас авсан',
  shelf_to_conceal: 'нуусан',
  shelf_loiter: 'тавиурын дэргэд удаан зогссон',
  head_turn: 'эргэн тойрноо харсан',
  crouch: 'бөхийсөн',
  exit_no_checkout: 'кассаар ороогүй гарсан',
  model_conceal: 'AI загвар нуух хөдөлгөөн харсан',
  model_alone: 'AI загвар нуух хөдөлгөөн харсан',
};

/** @param {ScoreAlert} alert @returns {string} */
export function scoreAlertText(alert) {
  // Only scores at the threshold (10+) alert, and the owner counts those as theft.
  return `Хулгай (оноо ${alert.score}): ${[...new Set(alert.signals.map((s) => SIGNAL_TEXT[s]))].join(', ')}`;
}

/** @param {HTMLElement} el @param {number} threshold */
export function createScoreMeter(el, threshold) {
  let shown = -1;
  return {
    /** @param {number} score */
    update(score) {
      if (score === shown) return; // avoid touching the DOM every frame
      shown = score;
      el.hidden = false;
      el.textContent = `Оноо ${score}/${threshold}`;
      el.classList.toggle('score--warn', score > 0 && score < threshold);
      el.classList.toggle('score--bad', score >= threshold);
    },
  };
}
