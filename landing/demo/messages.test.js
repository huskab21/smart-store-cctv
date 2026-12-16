// Run: node --test landing/demo/*.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { eventText, modelReadyText, modelText } from './messages.js';
import { scoreAlertText } from './score-meter.js';

test('rule events keep their Mongolian text and separate hiding places', () => {
  assert.deepEqual(eventText('left', { type: 'suspicious', place: 'pocket' }), { text: 'Зүүн гар: тавиураас авсан зүйлээ халаас руу хийлээ', isSuspicious: true });
  assert.ok(eventText('right', { type: 'suspicious', place: 'chest' }).text.includes('өвөр'));
  assert.equal(eventText('right', { type: 'put_back' }).isSuspicious, false);
});

test('a model hit names the place from the body zones, when there is one', () => {
  assert.equal(modelText({ prob: 0.874, place: 'pocket' }), 'AI загвар: нуух хөдөлгөөн · халаас (87%)');
  assert.equal(modelText({ prob: 0.9, place: 'chest' }), 'AI загвар: нуух хөдөлгөөн · өвөр (90%)');
  assert.equal(modelText({ prob: 0.9, place: null }), 'AI загвар: нуух хөдөлгөөн (90%)');
});

test('the log says when the trained model is in use', () => {
  assert.equal(modelReadyText({ trained: '2026-12-14' }), 'AI загвар бэлэн (сургасан: 2026-12-14)');
  assert.equal(modelReadyText({ trained: '' }), 'AI загвар бэлэн');
});

test('a score alert lists each sign once', () => {
  assert.equal(scoreAlertText({ score: 10, signals: ['shelf_reach', 'model_conceal'] }), 'Хулгай (оноо 10): тавиураас авсан, AI загвар нуух хөдөлгөөн харсан');
  assert.equal(scoreAlertText({ score: 17, signals: ['model_conceal', 'model_alone'] }), 'Хулгай (оноо 17): AI загвар нуух хөдөлгөөн харсан');
});
