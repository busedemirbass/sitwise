"""Unit tests for the SW-049 SUS score helper."""

from __future__ import annotations

import unittest

from ml.sus_score import compute_sus_score, summarize_sus


class SusScoreTest(unittest.TestCase):
    def test_extreme_and_neutral_scores(self) -> None:
        best = [5, 1, 5, 1, 5, 1, 5, 1, 5, 1]
        worst = [1, 5, 1, 5, 1, 5, 1, 5, 1, 5]
        neutral = [3] * 10

        self.assertEqual(compute_sus_score(best), 100.0)
        self.assertEqual(compute_sus_score(worst), 0.0)
        self.assertEqual(compute_sus_score(neutral), 50.0)

    def test_mixed_responses_and_summary(self) -> None:
        # odd: (4-1)*5 = 15, even: (5-2)*5 = 15 -> 30 * 2.5 = 75.0
        s1 = compute_sus_score([4, 2, 4, 2, 4, 2, 4, 2, 4, 2])
        self.assertEqual(s1, 75.0)
        summary = summarize_sus([s1, 85.0])
        self.assertEqual(summary["count"], 2.0)
        self.assertEqual(summary["mean"], 80.0)
        self.assertEqual(summary["min"], 75.0)
        self.assertEqual(summary["max"], 85.0)

    def test_invalid_inputs_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            compute_sus_score([3] * 9)
        with self.assertRaises(ValueError):
            compute_sus_score([6, 1, 5, 1, 5, 1, 5, 1, 5, 1])
        with self.assertRaises(ValueError):
            summarize_sus([])


if __name__ == "__main__":
    unittest.main()
