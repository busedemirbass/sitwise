/**
 * SW-078. The on-screen model. It reads the three posture numbers and the
 * iris centimetres. It does not see a camera frame.
 *
 * Posture is the scaled logistic regression from the training sittings.
 * Distance is a straight line from the iris centimetres toward the ruler.
 * The same weights are what Python writes in shippedModel.ts.
 */

import { shippedModel } from './shippedModel';

export type PostureLabel = 'dik' | 'one_egik' | 'kambur' | 'yana_yatik';

export type ModelGuess = {
  posture: PostureLabel;
  /** Share of the four class scores. 1 would mean the model is certain. */
  probability: number;
  distanceCm: number;
};

const SIDE_NECK = 0.12;
const SIDE_SHOULDER = 0.1;
const DROP_FROM_UPRIGHT = 0.08;

export function predictModel(
  neckRatio: number,
  shoulderTilt: number,
  noseShoulderDrop: number,
  distanceCm: number,
): ModelGuess {
  const raw = [neckRatio, shoulderTilt, noseShoulderDrop];
  const scaled = shippedModel.mean.map((center, index) => (raw[index] - center) / shippedModel.scale[index]);
  const scores = shippedModel.classes.map((_label, row) => {
    let score = shippedModel.intercept[row];
    for (let index = 0; index < scaled.length; index += 1) {
      score += shippedModel.coef[row][index] * scaled[index];
    }
    return score;
  });
  let best = 0;
  for (let row = 1; row < scores.length; row += 1) {
    if (scores[row] > scores[best]) best = row;
  }
  const peak = Math.max(...scores);
  const weights = scores.map((score) => Math.exp(score - peak));
  const probability = weights[best] / weights.reduce((sum, weight) => sum + weight, 0);
  return {
    posture: shippedModel.classes[best],
    probability,
    distanceCm: shippedModel.distanceCoef * distanceCm + shippedModel.distanceIntercept,
  };
}

/**
 * The sentence the screen keeps even when the model disagrees.
 * Side lean uses the gap between a side sit and the other sits.
 * A drop is this person's nose falling from their own upright calibration.
 */
export function ruleSentence(
  neckRatio: number,
  shoulderTilt: number,
  noseShoulderDrop: number,
  uprightNose: number | null,
): string {
  if (neckRatio >= SIDE_NECK || Math.abs(shoulderTilt) >= SIDE_SHOULDER) {
    return 'Yana yatıyorsun';
  }
  if (uprightNose == null) return 'Önce kalibrasyon';
  if (noseShoulderDrop < uprightNose - DROP_FROM_UPRIGHT) return 'Dik duruşundan düştün';
  return 'Dik duruşa yakın';
}

export const POSTURE_TEXT: Record<PostureLabel, string> = {
  dik: 'Dik',
  one_egik: 'Öne eğik',
  kambur: 'Kambur',
  yana_yatik: 'Yana yatık',
};
