import assert from 'node:assert/strict';
import { test } from 'node:test';

import { predictModel, ruleSentence } from './modelRunner.ts';
import { shippedChecks } from './shippedModel.ts';

test('the app model matches the Python weights on the stored checks', () => {
  for (const check of shippedChecks) {
    const guess = predictModel(check.neckRatio, check.shoulderTilt, check.noseShoulderDrop, check.distanceCm);
    assert.equal(guess.posture, check.posture);
    assert.ok(guess.probability > 0 && guess.probability <= 1);
    assert.ok(Math.abs(guess.distanceCm - check.distanceCmOut) < 1e-4);
  }
});

test('one guess stays under 10 milliseconds', () => {
  const started = performance.now();
  const times = 1000;
  for (let i = 0; i < times; i += 1) {
    predictModel(0.03, 0.01, 0.7, 60);
  }
  const each = (performance.now() - started) / times;
  assert.ok(each < 10, `each guess took ${each} ms`);
});

test('the rule names a side lean before it asks for calibration', () => {
  assert.equal(ruleSentence(0.25, 0.01, 0.7, null), 'Yana yatıyorsun');
  assert.equal(ruleSentence(0.03, 0.01, 0.7, null), 'Önce kalibrasyon');
  assert.equal(ruleSentence(0.03, 0.01, 0.5, 0.74), 'Dik duruşundan düştün');
  assert.equal(ruleSentence(0.03, 0.01, 0.72, 0.74), 'Dik duruşa yakın');
});
