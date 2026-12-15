// Mongolian text for rule events, shared by the live demo log.

/** @typedef {import('./rules.js').RuleEvent} RuleEvent */

const SIDE_NAME = { left: 'Зүүн гар', right: 'Баруун гар' };
const PLACE_NAME = { pocket: 'халаас', chest: 'өвөр', bag: 'уут / цүнх' };

/**
 * @param {'left'|'right'} side @param {RuleEvent} event
 * @returns {{text: string, isSuspicious: boolean}}
 */
export function eventText(side, event) {
  const who = SIDE_NAME[side];
  if (event.type === 'suspicious') {
    return { text: `${who}: тавиураас авсан зүйлээ ${PLACE_NAME[event.place]} руу хийлээ`, isSuspicious: true };
  }
  const texts = {
    picked: `${who}: тавиураас бараа авлаа`,
    put_back: `${who}: барааг буцааж тавилаа`,
    hold_timeout: `${who}: бараа гартаа удсан тул хяналтаас хаслаа`,
    hand_in_pocket: `${who}: хоосон гараа халаасандаа хийлээ (хэвийн)`,
  };
  return { text: texts[event.type], isSuspicious: false };
}

/** One line for a hit of the action model; the place comes from the body zones (халаас / өвөр / уут). @param {import('./action-watch.js').ActionHit} hit */
export function modelText(hit) {
  return `AI загвар: нуух хөдөлгөөн${hit.place ? ` · ${PLACE_NAME[hit.place]}` : ''} (${Math.round(hit.prob * 100)}%)`;
}

/** Logged once when the trained model is in use, so it is clear the page is not on the rules alone. @param {{trained: string}} model */
export function modelReadyText(model) {
  return `AI загвар бэлэн${model.trained ? ` (сургасан: ${model.trained})` : ''}`;
}

export const MODEL_FAILED_TEXT = 'AI загвар ачаалагдсангүй: зөвхөн дүрмээр ажиллана';

const CONFIRM_TEXT = {
  confirmed: { text: 'Тавиур шалгалт: тавиураас бараа дутсан нь харагдлаа, дохио батлагдлаа', isSuspicious: true },
  not_confirmed: { text: 'Тавиур шалгалт: тавиур өөрчлөгдөөгүй, бараа буцааж тавьсан эсвэл юу ч аваагүй байж магадгүй', isSuspicious: false },
  unknown: { text: 'Тавиур шалгалт: хүн тавиурын өмнөөс холдоогүй тул шалгаж чадсангүй', isSuspicious: false },
};

/** @param {import('./shelf-confirm.js').Verdict} verdict @returns {{text: string, isSuspicious: boolean}} */
export function confirmText(verdict) {
  return CONFIRM_TEXT[verdict];
}
