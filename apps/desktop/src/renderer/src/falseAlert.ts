/** SW-036. The click that says a posture alert was wrong. Numbers only, no image. */

export type StoredAlert = {
  session_id: string;
  ts: string;
  type: 'posture';
  severity: 'warn';
};

export type FalseClick = {
  alert_id: string;
  is_false: true;
};

export function postureAlertRecord(sessionId: string, at: Date): StoredAlert {
  return {
    session_id: sessionId,
    ts: at.toISOString(),
    type: 'posture',
    severity: 'warn',
  };
}

export function falseClick(alertId: string): FalseClick {
  return { alert_id: alertId, is_false: true };
}
