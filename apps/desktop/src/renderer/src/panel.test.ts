import assert from 'node:assert/strict';
import { test } from 'node:test';

import { buildPanel, formatMinutes, hourBars } from './panel.ts';

const day = new Date(2026, 11, 3, 15, 0, 0);

test('an hour with no rows stays empty', () => {
  const bars = hourBars([], day);
  assert.equal(bars.length, 10);
  assert.deepEqual(bars[0], { label: '09', good: 0, watch: 0, bad: 0, empty: 1 });
});

test('a side lean paints that hour as sit up', () => {
  const bars = hourBars(
    [
      {
        ts: new Date(2026, 11, 3, 14, 10).toISOString(),
        neckRatio: 0.27,
        shoulderTilt: -0.19,
        distanceCm: 45,
        state: 'ok',
      },
      {
        ts: new Date(2026, 11, 3, 14, 20).toISOString(),
        neckRatio: 0.02,
        shoulderTilt: 0.01,
        distanceCm: 55,
        state: 'ok',
      },
    ],
    day,
  );
  const hour = bars.find((bar) => bar.label === '14');
  assert.equal(hour?.bad, 1);
  assert.equal(hour?.good, 1);
  assert.equal(hour?.empty, 0);
});

test('the panel uses the server score and the measured distance', () => {
  const panel = buildPanel(
    { score: 82, goodMinutes: 252, alertCount: 6, avgBlink: 14 },
    [{ ts: new Date(2026, 11, 3, 10, 0).toISOString(), neckRatio: 0.02, shoulderTilt: 0, distanceCm: 58, state: 'ok' }],
    day,
  );
  assert.equal(panel.score, 82);
  assert.equal(formatMinutes(panel.goodMinutes), '4 sa 12 dk');
  assert.equal(panel.avgDistanceCm, 58);
  assert.equal(panel.dateLabel, '03.12.2026');
});
