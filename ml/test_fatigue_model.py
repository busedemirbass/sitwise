"""Fatigue model checks. No video."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from ml.fatigue_model import (
    AWAKE,
    DROWSY,
    MINUTES,
    fit_logistic,
    fold_rows,
    load_minutes,
    onnx_probability,
    predict,
    write_onnx,
)


def _row(person: str, label: str, perclos: float) -> dict[str, str]:
    return {
        "person_code": person,
        "label": label,
        "blinks": "10",
        "perclos": str(perclos),
        "yawns": "0",
        "mean_mar": "0.2",
        "head_motion": "0.1",
    }


def _separable() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for person in ("01", "02"):
        for _ in range(4):
            rows.append(_row(person, AWAKE, 0.05))
            rows.append(_row(person, DROWSY, 0.80))
    return rows


class FatigueModelTest(unittest.TestCase):
    def test_logistic_separates_a_held_out_person(self) -> None:
        rows = _separable()
        train = [row for row in rows if row["person_code"] != "02"]
        test = [row for row in rows if row["person_code"] == "02"]
        self.assertEqual(
            predict(train, test, "logistic_regression"), [row["label"] for row in test]
        )

    def test_majority_stays_near_chance_when_the_labels_are_even(self) -> None:
        rows = _separable()
        folds = fold_rows(rows, "synthetic", "majority", "2026-12-03T00:00:00+03:00")
        mean = folds[-1]
        self.assertEqual(mean["held_out"], "mean")
        self.assertEqual(mean["accuracy"], "0.5000")

    def test_one_person_cannot_be_split(self) -> None:
        text = "subject,level,blinks,perclos,yawns,mean_mar,head_motion\n04,0,1,0.1,0,0.2,0.1\n"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "minutes.csv"
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                load_minutes(path)

    def test_an_unknown_level_is_rejected(self) -> None:
        header = "subject,level,blinks,perclos,yawns,mean_mar,head_motion\n"
        body = "04,5,1,0.1,0,0.2,0.1\n05,0,1,0.1,0,0.2,0.1\n"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "minutes.csv"
            path.write_text(header + body, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Unexpected level"):
                load_minutes(path)

    def test_the_minute_file_keeps_every_person(self) -> None:
        rows, _version = load_minutes(MINUTES)
        people = {row["person_code"] for row in rows}
        self.assertEqual(len(people), 15)
        self.assertIn("45", people)
        self.assertEqual({row["label"] for row in rows}, {AWAKE, DROWSY})

    def test_onnx_matches_the_logistic_probability(self) -> None:
        rows = _separable()
        scaler, fitted = fit_logistic(rows)
        values = np.array([[10, 0.8, 0, 0.2, 0.1]], dtype=np.float32)
        expected = fitted.predict_proba(scaler.transform(values))[:, 1]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fatigue_v1.onnx"
            write_onnx(path, scaler, fitted)
            got = onnx_probability(path, values)
        self.assertEqual(got.shape, (1, 1))
        self.assertAlmostEqual(float(got[0, 0]), float(expected[0]), places=5)


if __name__ == "__main__":
    unittest.main()
