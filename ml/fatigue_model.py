"""Awake versus drowsy on UTA minute rows, split by person.

SW-083. Level 0 is awake and level 10 is drowsy. Each held-out person
is scored only after the model has trained on the other people. The
ONNX file is that same logistic regression fitted on every row.

    python -m ml.fatigue_model
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.preprocessing import StandardScaler

from ml.split import loso

FEATURES = ("blinks", "perclos", "yawns", "mean_mar", "head_motion")
AWAKE = "0"
DROWSY = "10"
MODELS = ("majority", "logistic_regression")
MINUTES = Path(__file__).resolve().parent / "results" / "uta_minutes.csv"
RESULTS = Path(__file__).resolve().parent / "results" / "fatigue.csv"
ONNX_PATH = Path(__file__).resolve().parent / "models" / "fatigue_v1.onnx"
FIELDS = (
    "created_at",
    "task",
    "data_version",
    "people",
    "features",
    "model",
    "held_out",
    "n_train",
    "n_test",
    "accuracy",
    "f1_drowsy",
    "note",
)
_NOTE = (
    "15 of 60 UTA-RLDD people; level 5 is not in this file; every minute "
    "row is kept; scores are leave-one-person-out; the ONNX file is fit "
    "on every row"
)


def load_minutes(path: Path) -> tuple[list[dict[str, str]], str]:
    if not path.is_file():
        raise ValueError(f"Minute file is missing: {path}")
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        raw = list(reader)
        fields = reader.fieldnames or []
    missing = [name for name in ("subject", "level", *FEATURES) if name not in fields]
    if missing:
        raise ValueError(f"{path.name} is missing {', '.join(missing)}")
    if not raw:
        raise ValueError(f"{path.name} has no minute rows")
    rows: list[dict[str, str]] = []
    for raw_row in raw:
        level = raw_row["level"]
        if level not in (AWAKE, DROWSY):
            raise ValueError(f"Unexpected level {level}")
        row = {"person_code": raw_row["subject"], "label": level}
        for name in FEATURES:
            try:
                float(raw_row[name])
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Bad {name} for subject {raw_row['subject']}"
                ) from exc
            row[name] = raw_row[name]
        rows.append(row)
    if len({row["person_code"] for row in rows}) < 2:
        raise ValueError("Leave-one-person-out needs at least two people.")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return rows, f"{path.name}:{digest}"


def predict(
    train: list[dict[str, str]], test: list[dict[str, str]], model: str
) -> list[str]:
    if not train or not test:
        raise ValueError("Train and test each need at least one row.")
    if model == "majority":
        guess = Counter(row["label"] for row in train).most_common(1)[0][0]
        return [guess] * len(test)
    if model == "logistic_regression":
        scaler, fitted = fit_logistic(train)
        return _labels(fitted, scaler.transform(_matrix(test)))
    raise ValueError(f"Unknown fatigue model {model}")


def fit_logistic(
    rows: list[dict[str, str]],
) -> tuple[StandardScaler, LogisticRegression]:
    scaler = StandardScaler()
    fitted = LogisticRegression(max_iter=1000, random_state=0)
    fitted.fit(scaler.fit_transform(_matrix(rows)), [row["label"] for row in rows])
    return scaler, fitted


def fold_rows(
    rows: list[dict[str, str]],
    version: str,
    model: str,
    created_at: str,
) -> list[dict[str, str]]:
    people = sorted({row["person_code"] for row in rows})
    written: list[dict[str, str]] = []
    for held_out, train, test in loso(rows):
        guessed = predict(train, test, model)
        truth = [row["label"] for row in test]
        written.append(
            _record(
                created_at,
                version,
                people,
                model,
                held_out,
                len(train),
                len(test),
                float(accuracy_score(truth, guessed)),
                float(f1_score(truth, guessed, pos_label=DROWSY, zero_division=0)),
                _NOTE,
            )
        )
    written.append(
        _record(
            created_at,
            version,
            people,
            model,
            "mean",
            int(round(sum(int(row["n_train"]) for row in written) / len(written))),
            int(round(sum(int(row["n_test"]) for row in written) / len(written))),
            sum(float(row["accuracy"]) for row in written) / len(written),
            sum(float(row["f1_drowsy"]) for row in written) / len(written),
            _NOTE + "; mean of the person folds; each person weighs the same",
        )
    )
    return written


def write_onnx(
    destination: Path, scaler: StandardScaler, model: LogisticRegression
) -> None:
    """Scaled logistic regression. The output is P(drowsy), UTA level 10."""
    if list(model.classes_) != [AWAKE, DROWSY]:
        raise ValueError("The drowsy class must be the positive class.")
    mean = np.asarray(scaler.mean_, dtype=np.float32)
    scale = np.asarray(scaler.scale_, dtype=np.float32)
    weight = np.asarray(model.coef_, dtype=np.float32).reshape(-1, 1)
    bias = np.asarray(model.intercept_, dtype=np.float32).reshape(1)
    features = helper.make_tensor_value_info(
        "features", TensorProto.FLOAT, [None, len(FEATURES)]
    )
    probability = helper.make_tensor_value_info(
        "drowsy_probability", TensorProto.FLOAT, [None, 1]
    )
    nodes = [
        helper.make_node("Sub", ["features", "mean"], ["centered"]),
        helper.make_node("Div", ["centered", "scale"], ["scaled"]),
        helper.make_node("MatMul", ["scaled", "weight"], ["logit"]),
        helper.make_node("Add", ["logit", "bias"], ["shifted"]),
        helper.make_node("Sigmoid", ["shifted"], ["drowsy_probability"]),
    ]
    graph = helper.make_graph(
        nodes,
        "sitwise_fatigue_v1",
        [features],
        [probability],
        [
            numpy_helper.from_array(mean, "mean"),
            numpy_helper.from_array(scale, "scale"),
            numpy_helper.from_array(weight, "weight"),
            numpy_helper.from_array(bias, "bias"),
        ],
    )
    document = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    document.doc_string = (
        "SitWise fatigue v1. Feature order: "
        + ", ".join(FEATURES)
        + ". Output is the probability of drowsy (UTA level 10)."
    )
    document.ir_version = 8
    onnx.checker.check_model(document)
    destination.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(document, destination)


def onnx_probability(path: Path, values: np.ndarray) -> np.ndarray:
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    result = session.run(None, {"features": np.asarray(values, dtype=np.float32)})
    return np.asarray(result[0], dtype=np.float32)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.fatigue_model")
    parser.add_argument("--minutes", type=Path, default=MINUTES)
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--onnx", type=Path, default=ONNX_PATH)
    args = parser.parse_args(argv)
    try:
        rows, version = load_minutes(args.minutes)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    created_at = datetime.now().astimezone().isoformat(timespec="seconds")
    written: list[dict[str, str]] = []
    for model in MODELS:
        written.extend(fold_rows(rows, version, model, created_at))
    _append(args.results, written)
    scaler, fitted = fit_logistic(rows)
    write_onnx(args.onnx, scaler, fitted)
    means = [row for row in written if row["held_out"] == "mean"]
    for row in means:
        print(
            f"{row['model']}: accuracy {row['accuracy']}, drowsy F1 {row['f1_drowsy']}"
        )
    print(f"wrote {args.results}")
    print(f"wrote {args.onnx}")
    return 0


def _matrix(rows: list[dict[str, str]]) -> np.ndarray:
    return np.array([[float(row[name]) for name in FEATURES] for row in rows])


def _labels(model: LogisticRegression, scaled: np.ndarray) -> list[str]:
    return [str(label) for label in model.predict(scaled)]


def _record(
    created_at: str,
    version: str,
    people: list[str],
    model: str,
    held_out: str,
    n_train: int,
    n_test: int,
    accuracy: float,
    f1: float,
    note: str,
) -> dict[str, str]:
    return {
        "created_at": created_at,
        "task": "fatigue",
        "data_version": version,
        "people": ",".join(people),
        "features": ",".join(FEATURES),
        "model": model,
        "held_out": held_out,
        "n_train": str(n_train),
        "n_test": str(n_test),
        "accuracy": f"{accuracy:.4f}",
        "f1_drowsy": f"{f1:.4f}",
        "note": note,
    }


def _append(destination: Path, rows: list[dict[str, str]]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    write_header = not destination.exists() or destination.stat().st_size == 0
    with destination.open("a", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(FIELDS), lineterminator="\n")
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    raise SystemExit(main())
