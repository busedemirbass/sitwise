/** Sentences for a gentle posture alert. The renderer cannot invent its own text. */
export const POSTURE_ALERT_TEXT = {
  one_egik: 'Bir süredir öne eğik duruyorsun.',
  kambur: 'Bir süredir kambur duruyorsun.',
  yana_yatik: 'Bir süredir yana yatıyorsun.',
} as const;

export type PostureAlertKind = keyof typeof POSTURE_ALERT_TEXT;

export function isPostureAlertKind(value: unknown): value is PostureAlertKind {
  return value === 'one_egik' || value === 'kambur' || value === 'yana_yatik';
}
