"""Minute-feature checks. No video and no UTA download."""

from __future__ import annotations

import unittest

from ml.fatigue import Sample, minute_rows, sample_from_landmarks


def _eye(openness: float) -> list[tuple[float, float]]:
    return [
        (0.0, 0.0),
        (0.3, -openness),
        (0.6, -openness),
        (1.0, 0.0),
        (0.6, openness),
        (0.3, openness),
    ]


def _face(
    ear_open: float, mouth: float, nose: tuple[float, float]
) -> list[tuple[float, float]]:
    points = [(0.0, 0.0)] * 400
    shape = _eye(ear_open)
    for index, point in zip((33, 160, 158, 133, 153, 144), shape, strict=True):
        points[index] = point
    for index, point in zip((362, 385, 387, 263, 373, 380), shape, strict=True):
        points[index] = (point[0] + 2, point[1])
    points[13] = (0.5, 0.0)
    points[14] = (0.5, mouth)
    points[78] = (0.0, 0.2)
    points[308] = (1.0, 0.2)
    points[1] = nose
    return points


class FatigueTest(unittest.TestCase):
    def test_a_blink_is_counted_when_the_eye_opens(self) -> None:
        samples = [
            Sample(0.0, 0.30, 0.2, 0.5, 0.5),
            Sample(0.1, 0.10, 0.2, 0.5, 0.5),
            Sample(0.2, 0.30, 0.2, 0.5, 0.5),
        ]
        rows = minute_rows(samples)
        self.assertEqual(rows[0]["blinks"], 1)
        self.assertEqual(rows[0]["minute"], 0)

    def test_perclos_uses_the_open_eye_of_the_same_video(self) -> None:
        samples = [Sample(index * 0.1, 0.30, 0.1, 0.5, 0.5) for index in range(8)]
        samples += [
            Sample(0.8 + index * 0.1, 0.02, 0.1, 0.5, 0.5) for index in range(2)
        ]
        row = minute_rows(samples)[0]
        self.assertAlmostEqual(float(row["perclos"]), 0.2)

    def test_a_long_mouth_opening_is_one_yawn(self) -> None:
        samples = [
            Sample(0.0, 0.30, 0.2, 0.5, 0.5),
            Sample(0.2, 0.30, 0.8, 0.5, 0.5),
            Sample(0.9, 0.30, 0.8, 0.5, 0.5),
            Sample(1.0, 0.30, 0.2, 0.5, 0.5),
        ]
        self.assertEqual(minute_rows(samples)[0]["yawns"], 1)

    def test_a_short_mouth_opening_is_not_a_yawn(self) -> None:
        samples = [
            Sample(0.0, 0.30, 0.9, 0.5, 0.5),
            Sample(0.2, 0.30, 0.2, 0.5, 0.5),
        ]
        self.assertEqual(minute_rows(samples)[0]["yawns"], 0)

    def test_head_motion_is_nose_speed(self) -> None:
        samples = [
            Sample(0.0, 0.30, 0.2, 0.0, 0.0),
            Sample(0.5, 0.30, 0.2, 0.3, 0.0),
        ]
        self.assertAlmostEqual(float(minute_rows(samples)[0]["head_motion"]), 0.6)

    def test_two_minutes_stay_apart(self) -> None:
        samples = [
            Sample(0.0, 0.30, 0.2, 0.5, 0.5),
            Sample(59.0, 0.30, 0.2, 0.5, 0.5),
            Sample(61.0, 0.10, 0.2, 0.5, 0.5),
            Sample(62.0, 0.30, 0.2, 0.5, 0.5),
        ]
        rows = minute_rows(samples)
        self.assertEqual([row["minute"] for row in rows], [0, 1])
        self.assertEqual(rows[0]["blinks"], 0)
        self.assertEqual(rows[1]["blinks"], 1)

    def test_landmarks_produce_an_ear(self) -> None:
        sample = sample_from_landmarks(_face(0.2, 0.3, (0.4, 0.6)), 1.0)
        self.assertIsNotNone(sample.ear)
        self.assertAlmostEqual(float(sample.mar or 0), 0.3)
        self.assertEqual((sample.nose_x, sample.nose_y), (0.4, 0.6))

    def test_a_missing_face_does_not_invent_a_blink(self) -> None:
        samples = [
            Sample(0.0, 0.10, None, None, None),
            Sample(0.1, None, None, None, None),
            Sample(0.2, 0.30, 0.2, 0.5, 0.5),
        ]
        self.assertEqual(minute_rows(samples)[0]["blinks"], 1)

    def test_a_video_with_no_face_still_has_a_minute(self) -> None:
        rows = minute_rows(
            [Sample(0.0, None, None, None, None), Sample(1.0, None, None, None, None)]
        )
        self.assertEqual(rows[0]["frames"], 2)
        self.assertEqual(rows[0]["frames_with_face"], 0)
        self.assertEqual(rows[0]["blinks"], 0)
        self.assertEqual(rows[0]["perclos"], 0.0)


if __name__ == "__main__":
    unittest.main()
