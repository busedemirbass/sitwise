/**
 * SW-047. One concrete desk suggestion after a saved upright calibration.
 * Distance bands follow the 40 / 60 / 80 cm ruler checks. A close screen
 * is the laptop case, so the advice is to raise it.
 */

import type { CalibrationProfile } from './calibration';

const CLOSE_CM = 50;
const FAR_CM = 75;
const SIDE_SHOULDER = 0.1;
const SIDE_NECK = 0.12;

export function deskAdvice(profile: CalibrationProfile): string[] {
  const distance = Math.round(profile.distanceCm);
  const lines: string[] = [];
  if (distance < CLOSE_CM) {
    lines.push(`Ekran yaklaşık ${distance} cm. Onu biraz uzağa al.`);
    lines.push('Ekranın üst kenarını göz hizasına yükselt.');
  } else if (distance > FAR_CM) {
    lines.push(`Ekran yaklaşık ${distance} cm. Onu biraz yaklaştır.`);
  } else {
    lines.push(`Ekran mesafesi uygun, yaklaşık ${distance} cm. Üst kenarı göz hizasında kalsın.`);
  }
  if (Math.abs(profile.shoulderMean) >= SIDE_SHOULDER) {
    lines.push('Bir omzun daha yüksek duruyor. Sandalyede iki omzu aynı hizaya getir.');
  }
  if (profile.neckMean >= SIDE_NECK) {
    lines.push('Kameraya tam karşı otur.');
  }
  return lines;
}
