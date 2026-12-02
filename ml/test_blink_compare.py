"""Blink comparison checks. No video."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ml.blink_compare import (
    OPEN_FILL,
    WINDOW,
    Counts,
    Recording,
    better_method,
    evaluate,
    f1_score,
    match_events,
    read_blink_frames,
    recording_from_frames,
    threshold_events,
    truth_events,
    window_at,
    write_results,
)


class BlinkCompareTest(unittest.TestCase):
    def test_tag_blink_id_ignores_comments(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "clip.tag"
            path.write_text("# glasses: NO\n0:-1:X\n59:4:X\n", encoding="utf-8")
            self.assertEqual(read_blink_frames(path), [(0, "-1"), (59, "4")])

    def test_a_late_label_uses_that_video_frame(self) -> None:
        ears: list[float | None] = [0.9] * 59 + [0.1, 0.1, 0.4]
        recording = recording_from_frames(ears, [(59, "1"), (60, "1"), (61, "-1")])
        self.assertEqual(threshold_events(recording.ears), [(WINDOW - 1, WINDOW)])
        self.assertIn(None, recording.blink_ids)
        self.assertEqual(recording.blink_ids[WINDOW - 1 :], ["1", "1", "-1"])

    def test_each_blink_id_is_one_event(self) -> None:
        self.assertEqual(truth_events(["-1", "1", "1", "-1", "2"]), [(1, 2), (4, 4)])

    def test_window_fills_a_missing_face_as_open(self) -> None:
        ears: list[float | None] = [None, 0.4]
        row = window_at(ears, 1)
        self.assertEqual(len(row), WINDOW)
        self.assertEqual(row[-1], 0.4)
        self.assertEqual(row[-2], OPEN_FILL)

    def test_threshold_counts_the_blink_when_the_eye_opens(self) -> None:
        ears: list[float | None] = [0.3, 0.1, None, 0.3]
        self.assertEqual(threshold_events(ears), [(1, 1)])
        self.assertEqual(threshold_events([0.1, 0.1]), [])

    def test_one_predicted_blink_matches_one_true_blink(self) -> None:
        self.assertEqual(match_events([(1, 3), (8, 9)], [(2, 4), (2, 3)]), (1, 1, 1))

    def test_f1_is_one_only_when_every_blink_matches(self) -> None:
        self.assertEqual(f1_score(2, 0, 0), 1.0)
        self.assertEqual(f1_score(0, 1, 1), 0.0)

    def test_a_dip_above_0_2_is_caught_by_the_window_only(self) -> None:
        blink = [0.25] * 6
        open_eye = [0.4] * 20
        ears: list[float | None] = open_eye + blink + open_eye
        ids = ["-1"] * 20 + ["1"] * 6 + ["-1"] * 20
        people = {
            "B1": [Recording(ears, ids)],
            "B2": [Recording(list(ears), list(ids))],
        }
        rows = evaluate(people)
        scores = {
            (row["method"], row["held_out"]): float(row["event_f1"]) for row in rows
        }
        self.assertGreater(scores[("window", "mean")], scores[("threshold", "mean")])
        self.assertEqual(scores[("threshold", "mean")], 0.0)
        self.assertEqual(better_method(rows), "window")

    def test_results_file_names_the_better_method(self) -> None:
        rows = [
            {
                "method": "threshold",
                "held_out": "mean",
                "event_f1": 0.5,
                "frame_f1": 0.4,
                "blinks_true": 2,
                "blinks_pred": 2,
            },
            {
                "method": "window",
                "held_out": "mean",
                "event_f1": 0.5,
                "frame_f1": 0.4,
                "blinks_true": 2,
                "blinks_pred": 2,
            },
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "blink.csv"
            write_results(path, rows)
            text = path.read_text(encoding="utf-8")
        self.assertIn("threshold method", text)
        self.assertNotIn("\r", text)


class CountShapeTest(unittest.TestCase):
    def test_blink_totals_come_from_the_event_counts(self) -> None:
        counts = Counts(1, 2, 3, 0, 0, 0)
        self.assertEqual(counts.blinks_true, 4)
        self.assertEqual(counts.blinks_pred, 3)


if __name__ == "__main__":
    unittest.main()
