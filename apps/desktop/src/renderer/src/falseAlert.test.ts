import assert from 'node:assert/strict';
import { test } from 'node:test';

import { falseClick, postureAlertRecord } from './falseAlert.ts';

test('a posture alert is a warn row for the open session', () => {
  const row = postureAlertRecord('session-1', new Date('2026-12-03T15:00:00.000Z'));
  assert.deepEqual(row, {
    session_id: 'session-1',
    ts: '2026-12-03T15:00:00.000Z',
    type: 'posture',
    severity: 'warn',
  });
});

test('the wrong-alert click names that alert and nothing else', () => {
  assert.deepEqual(falseClick('alert-9'), { alert_id: 'alert-9', is_false: true });
});
