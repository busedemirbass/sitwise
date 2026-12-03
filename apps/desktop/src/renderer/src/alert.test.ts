import assert from 'node:assert/strict';
import { test } from 'node:test';

import { COOLDOWN_MS, HOLD_MS, emptyAlertMemory, observeAlert } from './alert.ts';

test('upright posture never alerts', () => {
  const decision = observeAlert(emptyAlertMemory, 'dik', 0.9, 20_000);
  assert.equal(decision.notify, null);
});

test('a weak guess does not start the wait', () => {
  const first = observeAlert(emptyAlertMemory, 'kambur', 0.49, 0);
  const later = observeAlert(first.memory, 'kambur', 0.9, HOLD_MS);
  assert.equal(later.notify, null);
});

test('the same problem alerts once, then waits five minutes', () => {
  const started = observeAlert(emptyAlertMemory, 'kambur', 0.8, 0);
  const early = observeAlert(started.memory, 'kambur', 0.8, HOLD_MS - 1);
  assert.equal(early.notify, null);
  const sent = observeAlert(early.memory, 'kambur', 0.8, HOLD_MS);
  assert.equal(sent.notify, 'kambur');
  const again = observeAlert(sent.memory, 'kambur', 0.8, HOLD_MS + COOLDOWN_MS - 1);
  assert.equal(again.notify, null);
  const afterQuiet = observeAlert(again.memory, 'kambur', 0.8, HOLD_MS + COOLDOWN_MS);
  assert.equal(afterQuiet.notify, 'kambur');
});

test('a different problem can alert during the other cooldown', () => {
  const slouch = observeAlert(emptyAlertMemory, 'kambur', 0.8, 0);
  const sent = observeAlert(slouch.memory, 'kambur', 0.8, HOLD_MS);
  const leaned = observeAlert(sent.memory, 'yana_yatik', 0.8, HOLD_MS);
  const side = observeAlert(leaned.memory, 'yana_yatik', 0.8, HOLD_MS + HOLD_MS);
  assert.equal(side.notify, 'yana_yatik');
});

test('sitting up ends the wait, and the cooldown still holds', () => {
  const started = observeAlert(emptyAlertMemory, 'one_egik', 0.8, 0);
  const sent = observeAlert(started.memory, 'one_egik', 0.8, HOLD_MS);
  const upright = observeAlert(sent.memory, 'dik', 0.9, HOLD_MS + 1_000);
  const back = observeAlert(upright.memory, 'one_egik', 0.8, HOLD_MS + 2_000);
  const tooSoon = observeAlert(back.memory, 'one_egik', 0.8, HOLD_MS + 2_000 + HOLD_MS);
  assert.equal(tooSoon.notify, null);
});
