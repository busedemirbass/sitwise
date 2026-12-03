/**
 * SW-039. Today's panel from numbers the server already stored.
 * An hour with no rows stays empty. A side lean uses the same neck and
 * shoulder cut as the on-screen rule.
 */

export const PANEL_HOURS = [9, 10, 11, 12, 13, 14, 15, 16, 17, 18] as const;

const SIDE_NECK = 0.12;
const SIDE_SHOULDER = 0.1;

export type DaySample = {
  ts: string;
  neckRatio: number;
  shoulderTilt: number;
  distanceCm: number;
  state: string;
};

export type HourBar = {
  label: string;
  good: number;
  watch: number;
  bad: number;
  empty: number;
};

export type DaySummary = {
  score: number;
  goodMinutes: number;
  alertCount: number;
  avgBlink: number;
};

export type PanelDay = DaySummary & {
  dateLabel: string;
  avgDistanceCm: number | null;
  hours: HourBar[];
};

export function localDateString(day: Date): string {
  const month = String(day.getMonth() + 1).padStart(2, '0');
  const date = String(day.getDate()).padStart(2, '0');
  return `${day.getFullYear()}-${month}-${date}`;
}

export function startOfLocalDay(day: Date): Date {
  return new Date(day.getFullYear(), day.getMonth(), day.getDate());
}

function tone(sample: DaySample): 'good' | 'watch' | 'bad' {
  if (sample.neckRatio >= SIDE_NECK || Math.abs(sample.shoulderTilt) >= SIDE_SHOULDER) return 'bad';
  const state = sample.state.trim().toLowerCase();
  if (state === 'bad') return 'bad';
  if (state === 'warn' || state === 'warning') return 'watch';
  return 'good';
}

export function hourBars(samples: readonly DaySample[], day: Date): HourBar[] {
  const start = startOfLocalDay(day).getTime();
  const counts = new Map<number, { good: number; watch: number; bad: number }>();
  for (const sample of samples) {
    const at = new Date(sample.ts).getTime();
    if (Number.isNaN(at) || at < start || at >= start + 24 * 60 * 60 * 1000) continue;
    const hour = new Date(at).getHours();
    const bucket = counts.get(hour) ?? { good: 0, watch: 0, bad: 0 };
    bucket[tone(sample)] += 1;
    counts.set(hour, bucket);
  }
  return PANEL_HOURS.map((hour) => {
    const bucket = counts.get(hour);
    const label = String(hour).padStart(2, '0');
    if (!bucket || bucket.good + bucket.watch + bucket.bad === 0) {
      return { label, good: 0, watch: 0, bad: 0, empty: 1 };
    }
    return { label, good: bucket.good, watch: bucket.watch, bad: bucket.bad, empty: 0 };
  });
}

export function formatMinutes(total: number): string {
  const minutes = Math.max(0, Math.round(total));
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} dk`;
  return `${hours} sa ${rest} dk`;
}

export function buildPanel(summary: DaySummary, samples: readonly DaySample[], day: Date): PanelDay {
  const distances = samples.map((sample) => sample.distanceCm).filter((value) => Number.isFinite(value));
  const avgDistanceCm =
    distances.length === 0 ? null : distances.reduce((sum, value) => sum + value, 0) / distances.length;
  return {
    ...summary,
    dateLabel: `${String(day.getDate()).padStart(2, '0')}.${String(day.getMonth() + 1).padStart(2, '0')}.${day.getFullYear()}`,
    avgDistanceCm,
    hours: hourBars(samples, day),
  };
}
