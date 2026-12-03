/**
 * SW-035. A gentle alert when the posture model stays sure about one problem.
 *
 * The bad posture has to last 10 seconds, the same span as one posture summary.
 * The same problem is then quiet for 5 minutes. Upright, or a weak guess, waits.
 */

import type { PostureAlertKind } from '../../shared/postureAlert';

type PostureGuess = 'dik' | PostureAlertKind;

export const HOLD_MS = 10_000;
export const COOLDOWN_MS = 5 * 60 * 1000;
export const MIN_PROBABILITY = 0.5;

export type AlertMemory = {
  kind: PostureAlertKind | null;
  sinceMs: number | null;
  lastSentMs: Partial<Record<PostureAlertKind, number>>;
};

export const emptyAlertMemory: AlertMemory = {
  kind: null,
  sinceMs: null,
  lastSentMs: {},
};

export type AlertDecision = {
  memory: AlertMemory;
  notify: PostureAlertKind | null;
};

export function observeAlert(
  memory: AlertMemory,
  posture: PostureGuess,
  probability: number,
  nowMs: number,
): AlertDecision {
  const problem = posture !== 'dik' && probability >= MIN_PROBABILITY ? posture : null;
  if (problem == null) {
    return {
      memory: { kind: null, sinceMs: null, lastSentMs: memory.lastSentMs },
      notify: null,
    };
  }
  const sinceMs = memory.kind === problem && memory.sinceMs != null ? memory.sinceMs : nowMs;
  const held = nowMs - sinceMs >= HOLD_MS;
  const lastSent = memory.lastSentMs[problem];
  const cooled = lastSent == null || nowMs - lastSent >= COOLDOWN_MS;
  if (!held || !cooled) {
    return {
      memory: { kind: problem, sinceMs, lastSentMs: memory.lastSentMs },
      notify: null,
    };
  }
  return {
    memory: {
      kind: problem,
      sinceMs,
      lastSentMs: { ...memory.lastSentMs, [problem]: nowMs },
    },
    notify: problem,
  };
}
