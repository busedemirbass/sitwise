"""Fit the on-screen models and write their weights for the desktop app.

SW-078. Same estimators as the SW-076 comparison: a scaled logistic
regression for posture, and a straight line for distance. Recordings stay
outside the repository. The written file contains weights and a few
anonymous number checks, never a person code or a file name.

    python -m ml.export_app_model --data /path/outside/the/repo
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.preprocessing import StandardScaler

POSTURE_FEATURES = ("neckRatio", "shoulderTilt", "noseShoulderDrop")
POSTURE_LABELS = ("dik", "one_egik", "kambur", "yana_yatik")
RULER_CM = (40.0, 60.0, 80.0)
_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")
DESTINATION = (
    Path(__file__).resolve().parents[1]
    / "apps"
    / "desktop"
    / "src"
    / "renderer"
    / "src"
    / "shippedModel.ts"
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.export_app_model")
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=DESTINATION)
    args = parser.parse_args(argv)
    try:
        rows = _load_latest(args.data)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    posture = _posture_rows(rows)
    distance = _distance_rows(rows)
    if len({row["person_code"] for row in posture}) < 2:
        print("Need posture rows from at least two people.", file=sys.stderr)
        return 2
    weights = _fit(posture, distance)
    args.out.write_text(_typescript(weights), encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")
    return 0


def _load_latest(directory: Path) -> list[dict[str, str]]:
    files = sorted(path for path in directory.glob("*.csv") if path.is_file())
    if not files:
        raise ValueError(f"No CSV files in {directory}")
    groups: dict[str, list[Path]] = {}
    for path in files:
        groups.setdefault(path.name.split("_", 1)[0], []).append(path)
    chosen: list[Path] = []
    for code in sorted(groups):
        ranked = sorted(groups[code], key=_session_key)
        chosen.append(ranked[-1])
    rows: list[dict[str, str]] = []
    for path in chosen:
        with path.open(newline="") as handle:
            rows.extend(csv.DictReader(handle))
    return rows


def _session_key(path: Path) -> str:
    match = _DATE.search(path.name)
    if match is None:
        raise ValueError(f"{path.name} has no session date")
    return match.group(1)


def _posture_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    kept = []
    for row in rows:
        if row.get("label") not in POSTURE_LABELS:
            continue
        if any(not row.get(name, "").strip() for name in POSTURE_FEATURES):
            continue
        kept.append(row)
    if not kept:
        raise ValueError("No posture rows with neck, shoulder and nose values.")
    return kept


def _distance_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    kept = []
    for row in rows:
        if row.get("label") != "mesafe_cm":
            continue
        iris = row.get("distanceCm", "").strip()
        ruler = row.get("distance_cm", "").strip()
        if not iris or not ruler:
            continue
        if float(ruler) not in RULER_CM or float(iris) <= 0:
            continue
        kept.append(row)
    if not kept:
        raise ValueError("No distance rows with a ruler value of 40, 60 or 80.")
    return kept


def _fit(
    posture: list[dict[str, str]], distance: list[dict[str, str]]
) -> dict[str, object]:
    x_posture = np.array(
        [[float(row[name]) for name in POSTURE_FEATURES] for row in posture],
        dtype=float,
    )
    y_posture = [row["label"] for row in posture]
    scaler = StandardScaler()
    scaled = scaler.fit_transform(x_posture)
    posture_model = LogisticRegression(max_iter=1000, random_state=0)
    posture_model.fit(scaled, y_posture)

    x_distance = np.array([[float(row["distanceCm"])] for row in distance], dtype=float)
    y_distance = np.array([float(row["distance_cm"]) for row in distance], dtype=float)
    distance_model = LinearRegression()
    distance_model.fit(x_distance, y_distance)

    checks = _checks(posture, posture_model, scaler, distance, distance_model)
    return {
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "classes": [str(label) for label in posture_model.classes_],
        "coef": posture_model.coef_.tolist(),
        "intercept": posture_model.intercept_.tolist(),
        "distance_coef": float(distance_model.coef_[0]),
        "distance_intercept": float(distance_model.intercept_),
        "checks": checks,
    }


def _checks(
    posture: list[dict[str, str]],
    posture_model: LogisticRegression,
    scaler: StandardScaler,
    distance: list[dict[str, str]],
    distance_model: LinearRegression,
) -> list[dict[str, float | str]]:
    checks: list[dict[str, float | str]] = []
    for label in POSTURE_LABELS:
        pool = [row for row in posture if row["label"] == label]
        row = pool[len(pool) // 2]
        features = [float(row[name]) for name in POSTURE_FEATURES]
        predicted = str(posture_model.predict(scaler.transform([features]))[0])
        checks.append(
            {
                "neckRatio": features[0],
                "shoulderTilt": features[1],
                "noseShoulderDrop": features[2],
                "distanceCm": 60.0,
                "posture": predicted,
                "distanceCmOut": float(distance_model.predict([[60.0]])[0]),
            }
        )
    for iris in (45.0, 70.0):
        predicted_cm = float(distance_model.predict([[iris]])[0])
        checks.append(
            {
                "neckRatio": 0.03,
                "shoulderTilt": 0.0,
                "noseShoulderDrop": 0.7,
                "distanceCm": iris,
                "posture": str(
                    posture_model.predict(scaler.transform([[0.03, 0.0, 0.7]]))[0]
                ),
                "distanceCmOut": predicted_cm,
            }
        )
    return checks


def _typescript(weights: dict[str, object]) -> str:
    checks = weights["checks"]
    assert isinstance(checks, list)
    lines = [
        "// Generated by python -m ml.export_app_model. Do not edit by hand.",
        "// Weights only. No recording and no person code.",
        "",
        "export const shippedModel = {",
        f"  mean: {_nums(weights['mean'])},",
        f"  scale: {_nums(weights['scale'])},",
        f"  classes: {_strings(weights['classes'])},",
        "  coef: [",
    ]
    coef = weights["coef"]
    assert isinstance(coef, list)
    for row in coef:
        lines.append(f"    {_nums(row)},")
    lines.extend(
        [
            "  ],",
            f"  intercept: {_nums(weights['intercept'])},",
            f"  distanceCoef: {_num(weights['distance_coef'])},",
            f"  distanceIntercept: {_num(weights['distance_intercept'])},",
            "} as const;",
            "",
            "export const shippedChecks = [",
        ]
    )
    for check in checks:
        assert isinstance(check, dict)
        lines.append(
            "  { neckRatio: %s, shoulderTilt: %s, noseShoulderDrop: %s, distanceCm: %s, posture: %s, distanceCmOut: %s },"
            % (
                _num(check["neckRatio"]),
                _num(check["shoulderTilt"]),
                _num(check["noseShoulderDrop"]),
                _num(check["distanceCm"]),
                _quote(str(check["posture"])),
                _num(check["distanceCmOut"]),
            )
        )
    lines.extend(["] as const;", ""])
    return "\n".join(lines)


def _nums(values: object) -> str:
    assert isinstance(values, list)
    return "[" + ", ".join(_num(value) for value in values) + "]"


def _strings(values: object) -> str:
    assert isinstance(values, list)
    return "[" + ", ".join(_quote(str(value)) for value in values) + "]"


def _quote(value: str) -> str:
    return "'" + value.replace("'", "") + "'"


def _num(value: object) -> str:
    return f"{float(value):.8f}"


if __name__ == "__main__":
    raise SystemExit(main())
