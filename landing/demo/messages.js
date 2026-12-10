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
    const after = Number.isFinite(event.afterMs) && event.afterMs > 0 ? ` (${(event.afterMs / 1000).toFixed(1)} сек-ийн дараа)` : '';
    return { text: `${who}: тавиураас авсан зүйлээ ${PLACE_NAME[event.place]} руу хийж, харагдахгүй болгов${after}`, isSuspicious: true };
  }
  const texts = {
    picked: `${who}: тавиураас бараа авлаа`,
    put_back: `${who}: барааг буцааж тавилаа`,
    carried: `${who}: бараагаа ил барьж явна (гар эсвэл сагсанд харагдаж байна), хэвийн`,
    hold_timeout: `${who}: бараа гартаа удсан тул хяналтаас хаслаа`,
    hand_in_pocket: `${who}: хоосон гараа халаасандаа хийлээ (хэвийн)`,
  };
  return { text: texts[event.type], isSuspicious: false };
}

const CONFIRM_TEXT = {
  confirmed: { text: 'Тавиур шалгалт: тавиураас бараа дутсан нь харагдлаа, дохио батлагдлаа', isSuspicious: true },
  not_confirmed: { text: 'Тавиур шалгалт: тавиур өөрчлөгдөөгүй, бараа буцааж тавьсан эсвэл юу ч аваагүй байж магадгүй', isSuspicious: false },
  unknown: { text: 'Тавиур шалгалт: хүн тавиурын өмнөөс холдоогүй тул шалгаж чадсангүй', isSuspicious: false },
};

/** @param {import('./shelf-confirm.js').Verdict} verdict @returns {{text: string, isSuspicious: boolean}} */
export function confirmText(verdict) {
  return CONFIRM_TEXT[verdict];
}
