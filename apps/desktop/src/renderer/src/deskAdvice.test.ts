import assert from 'node:assert/strict';
import { test } from 'node:test';

import { deskAdvice } from './deskAdvice.ts';
import type { CalibrationProfile } from './calibration.ts';

function profile(distanceCm: number, shoulderMean = 0, neckMean = 0): CalibrationProfile {
  return {
    neckMean,
    neckStd: 0,
    shoulderMean,
    shoulderStd: 0,
    distanceCm,
    noseShoulderDropMean: 0.74,
  };
}

test('a close screen asks to move it back and raise it', () => {
  const lines = deskAdvice(profile(42));
  assert.equal(lines[0], 'Ekran yaklaşık 42 cm. Onu biraz uzağa al.');
  assert.equal(lines[1], 'Ekranın üst kenarını göz hizasına yükselt.');
});

test('a mid-range screen still produces one suggestion', () => {
  const lines = deskAdvice(profile(60));
  assert.equal(lines.length, 1);
  assert.match(lines[0], /uygun/);
});

test('a far screen asks to bring it closer', () => {
  assert.match(deskAdvice(profile(82))[0], /yaklaştır/);
});

test('an uneven shoulder adds its own sentence', () => {
  const lines = deskAdvice(profile(60, 0.2));
  assert.equal(lines.length, 2);
  assert.match(lines[1], /omz/);
});
