"""Compare two blink detectors on Eyeblink8. Videos stay outside the repo.

The fixed method is the client's rule: an eye below 0.2 that then rises.
The window method is a logistic regression on the last 13 EAR values.
People are left out one at a time. Eyeblink8 pairs its clips as
1 with 2, 3 with 4, 8 with 9, and 10 with 11.

    python -m ml.blink_compare --data /path/to/eyeblink8 --out ml/results/blink.csv
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime
from io import StringIO
from pathlib import Path

from ml.fatigue import EAR_BLINK

WINDOW = 13
OPEN_FILL = 0.3
# Published clip pairing. Four people is a method check, not a population.
PEOPLE: dict[str, tuple[str, ...]] = {
    "B1": ("1", "2"),
    "B2": ("3", "4"),
    "B3": ("8", "9"),
    "B4": ("10", "11"),
}


@dataclass(frozen=True)
class Recording:
    ears: list[float | None]
    blink_ids: list[str | None]


@dataclass(frozen=True)
class WindowModel:
    mean: tuple[float, ...]
    scale: tuple[float, ...]
    coef: tuple[float, ...]
    intercept: float


@dataclass(frozen=True)
class Counts:
    event_tp: int
    event_fp: int
    event_fn: int
    frame_tp: int
    frame_fp: int
    frame_fn: int

    @property
    def blinks_true(self) -> int:
        return self.event_tp + self.event_fn

    @property
    def blinks_pred(self) -> int:
        return self.event_tp + self.event_fp


def read_blink_frames(path: Path) -> list[tuple[int, str]]:
    """Frame number and blink id. -1 is an open frame. Any other id is a blink."""
    rows: list[tuple[int, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line[:1].isdigit():
            continue
        frame_text, blink_id, _rest = line.split(":", 2)
        rows.append((int(frame_text), blink_id))
    if not rows:
        raise ValueError(f"No frames in {path.name}")
    return rows


def recording_from_frames(
    ears: list[float | None], frames: list[tuple[int, str]]
) -> Recording:
    """Place each label on its own frame number.

    A tag that starts at frame 59 is not the start of the video. A few real
    frames before the first label stay in the list so the window can see them,
    and those frames are not scored.
    """
    by_frame = {frame: blink_id for frame, blink_id in frames}
    labeled = sorted(by_frame)
    start = labeled[0]
    end = min(labeled[-1], len(ears) - 1)
    if end < start:
        raise ValueError("The blink labels start after the last video frame.")
    context = max(0, start - (WINDOW - 1))
    chosen = [ears[frame] for frame in range(context, end + 1)]
    ids: list[str | None] = [by_frame.get(frame) for frame in range(context, end + 1)]
    return Recording(chosen, ids)


def truth_events(blink_ids: list[str | None]) -> list[tuple[int, int]]:
    """One inclusive span per blink id. A new id, a gap, or -1 ends the blink."""
    events: list[tuple[int, int]] = []
    start: int | None = None
    current: str | None = None
    for index, blink_id in enumerate(blink_ids):
        if blink_id is None or blink_id == "-1":
            if start is not None:
                events.append((start, index - 1))
            start = None
            current = None
            continue
        if blink_id != current:
            if start is not None:
                events.append((start, index - 1))
            start = index
            current = blink_id
    if start is not None:
        events.append((start, len(blink_ids) - 1))
    return events


def window_at(ears: list[float | None], index: int) -> list[float]:
    """The last 13 EAR values ending at index. A missing face is filled as open."""
    values: list[float] = []
    for cursor in range(index - WINDOW + 1, index + 1):
        ear = ears[cursor] if 0 <= cursor < len(ears) else None
        values.append(OPEN_FILL if ear is None else ear)
    return values


def threshold_flags(ears: list[float | None]) -> list[bool]:
    return [ear is not None and ear < EAR_BLINK for ear in ears]


def threshold_events(ears: list[float | None]) -> list[tuple[int, int]]:
    """Same rule as the client: count the blink when the eye rises back to 0.2.

    A missing face keeps the closed state and does not start or end a blink.
    A blink that never reopens is not counted.
    """
    closed = False
    start: int | None = None
    last: int | None = None
    events: list[tuple[int, int]] = []
    for index, ear in enumerate(ears):
        if ear is None:
            continue
        now_closed = ear < EAR_BLINK
        if now_closed and not closed:
            start = index
        if closed and not now_closed and start is not None and last is not None:
            events.append((start, last))
            start = None
        if now_closed:
            last = index
        closed = now_closed
    return events


def runs_that_reopen(flags: list[bool]) -> list[tuple[int, int]]:
    """A predicted blink is a run of positive frames that then turns off."""
    closed = False
    start: int | None = None
    last: int | None = None
    events: list[tuple[int, int]] = []
    for index, flag in enumerate(flags):
        if flag and not closed:
            start = index
        if closed and not flag and start is not None and last is not None:
            events.append((start, last))
            start = None
        if flag:
            last = index
        closed = flag
    return events


def match_events(
    truth: list[tuple[int, int]], predicted: list[tuple[int, int]]
) -> tuple[int, int, int]:
    """A predicted blink matches a true blink when the two spans overlap."""
    used: set[int] = set()
    matched = 0
    for start, end in predicted:
        for index, (true_start, true_end) in enumerate(truth):
            if index in used:
                continue
            if start <= true_end and true_start <= end:
                used.add(index)
                matched += 1
                break
    return matched, len(predicted) - matched, len(truth) - matched


def frame_counts(truth: list[bool], predicted: list[bool]) -> tuple[int, int, int]:
    if len(truth) != len(predicted):
        raise ValueError("Frame lists must be the same length.")
    tp = fp = fn = 0
    for actual, guess in zip(truth, predicted, strict=True):
        if actual and guess:
            tp += 1
        elif guess:
            fp += 1
        elif actual:
            fn += 1
    return tp, fp, fn


def f1_score(tp: int, fp: int, fn: int) -> float:
    if tp == 0:
        return 0.0
    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    return 2 * precision * recall / (precision + recall)


def _known(recording: Recording) -> list[tuple[int, bool]]:
    """Labeled frames only. A missing tag on a frame is not an open eye."""
    if len(recording.ears) != len(recording.blink_ids):
        raise ValueError("EAR and blink labels must be the same length.")
    return [
        (index, blink_id != "-1")
        for index, blink_id in enumerate(recording.blink_ids)
        if blink_id is not None
    ]


def _on_labeled_frames(
    events: list[tuple[int, int]], blink_ids: list[str | None]
) -> list[tuple[int, int]]:
    return [
        (start, end)
        for start, end in events
        if any(blink_ids[index] is not None for index in range(start, end + 1))
    ]


def _add(left: Counts, right: Counts) -> Counts:
    return Counts(
        left.event_tp + right.event_tp,
        left.event_fp + right.event_fp,
        left.event_fn + right.event_fn,
        left.frame_tp + right.frame_tp,
        left.frame_fp + right.frame_fp,
        left.frame_fn + right.frame_fn,
    )


def _frame_counts_on_labels(
    recording: Recording, flags: list[bool]
) -> tuple[int, int, int]:
    known = _known(recording)
    return frame_counts(
        [label for _index, label in known],
        [flags[index] for index, _label in known],
    )


def _threshold_counts(recording: Recording) -> Counts:
    event_tp, event_fp, event_fn = match_events(
        truth_events(recording.blink_ids),
        _on_labeled_frames(threshold_events(recording.ears), recording.blink_ids),
    )
    frame_tp, frame_fp, frame_fn = _frame_counts_on_labels(
        recording, threshold_flags(recording.ears)
    )
    return Counts(event_tp, event_fp, event_fn, frame_tp, frame_fp, frame_fn)


def fit_window(recordings: list[Recording]) -> WindowModel:
    rows: list[list[float]] = []
    target: list[int] = []
    for recording in recordings:
        for index, label in _known(recording):
            rows.append(window_at(recording.ears, index))
            target.append(1 if label else 0)
    if len(set(target)) < 2:
        raise ValueError("Training needs both blink frames and open frames.")
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler()
    scaled = scaler.fit_transform(rows)
    model = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=0)
    model.fit(scaled, target)
    scale = tuple(1.0 if value <= 0 else float(value) for value in scaler.scale_)
    return WindowModel(
        tuple(float(value) for value in scaler.mean_),
        scale,
        tuple(float(value) for value in model.coef_[0]),
        float(model.intercept_[0]),
    )


def predict_flags(model: WindowModel, ears: list[float | None]) -> list[bool]:
    flags: list[bool] = []
    for index in range(len(ears)):
        row = window_at(ears, index)
        score = model.intercept
        for value, mean, scale, coef in zip(
            row, model.mean, model.scale, model.coef, strict=True
        ):
            score += coef * ((value - mean) / scale)
        flags.append(score >= 0)
    return flags


def _window_counts(model: WindowModel, recording: Recording) -> Counts:
    flags = predict_flags(model, recording.ears)
    event_tp, event_fp, event_fn = match_events(
        truth_events(recording.blink_ids),
        _on_labeled_frames(runs_that_reopen(flags), recording.blink_ids),
    )
    frame_tp, frame_fp, frame_fn = _frame_counts_on_labels(recording, flags)
    return Counts(event_tp, event_fp, event_fn, frame_tp, frame_fp, frame_fn)


def _sum_counts(recordings: list[Recording], count_one) -> Counts:
    total = Counts(0, 0, 0, 0, 0, 0)
    for recording in recordings:
        total = _add(total, count_one(recording))
    return total


def evaluate(
    by_person: dict[str, list[Recording]],
) -> list[dict[str, float | int | str]]:
    """One row per method per held-out person, then the mean of those people."""
    names = list(by_person)
    rows: list[dict[str, float | int | str]] = []
    threshold_f1: list[float] = []
    window_f1: list[float] = []
    for held_out in names:
        others = [
            recording
            for name in names
            if name != held_out
            for recording in by_person[name]
        ]
        model = fit_window(others)
        for method, counts in (
            ("threshold", _sum_counts(by_person[held_out], _threshold_counts)),
            (
                "window",
                _sum_counts(
                    by_person[held_out], lambda item: _window_counts(model, item)
                ),
            ),
        ):
            event = f1_score(counts.event_tp, counts.event_fp, counts.event_fn)
            frame = f1_score(counts.frame_tp, counts.frame_fp, counts.frame_fn)
            if method == "threshold":
                threshold_f1.append(event)
            else:
                window_f1.append(event)
            rows.append(_row(method, held_out, event, frame, counts))
    rows.append(_mean_row("threshold", threshold_f1, rows))
    rows.append(_mean_row("window", window_f1, rows))
    return rows


def _row(
    method: str, held_out: str, event_f1: float, frame_f1: float, counts: Counts
) -> dict[str, float | int | str]:
    return {
        "method": method,
        "held_out": held_out,
        "event_f1": event_f1,
        "frame_f1": frame_f1,
        "blinks_true": counts.blinks_true,
        "blinks_pred": counts.blinks_pred,
    }


def _mean_row(
    method: str, scores: list[float], rows: list[dict[str, float | int | str]]
) -> dict[str, float | int | str]:
    same = [
        row for row in rows if row["method"] == method and row["held_out"] != "mean"
    ]
    frames = [float(row["frame_f1"]) for row in same]
    true = sum(int(row["blinks_true"]) for row in same)
    pred = sum(int(row["blinks_pred"]) for row in same)
    return {
        "method": method,
        "held_out": "mean",
        "event_f1": sum(scores) / len(scores),
        "frame_f1": sum(frames) / len(frames),
        "blinks_true": true,
        "blinks_pred": pred,
    }


def better_method(rows: list[dict[str, float | int | str]]) -> str:
    scores = {
        str(row["method"]): float(row["event_f1"])
        for row in rows
        if row["held_out"] == "mean"
    }
    if scores["window"] > scores["threshold"]:
        return "window"
    return "threshold"


def write_results(destination: Path, rows: list[dict[str, float | int | str]]) -> None:
    winner = better_method(rows)
    if winner == "threshold":
        kept = "The client already uses this 0.2 rule, so the blink counter stays."
    else:
        kept = "The window method replaces the 0.2 rule in the client."
    winner_f1 = max(float(row["event_f1"]) for row in rows if row["held_out"] == "mean")
    shortfall = ""
    if winner_f1 < 0.85:
        shortfall = " The 0.85 target is the product requirement and is not met here."
    note = (
        "Eyeblink8 clips 1+2, 3+4, 8+9, 10+11 are the four people. "
        "Each label sits on the frame number in the tag. Videos are not stored. "
        "Event F1 counts a blink when the closed run ends and the spans overlap. "
        f"The higher mean event F1 is the {winner} method. {kept} "
        "Four people is a method check, not a claim for everyone."
        f"{shortfall}"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    fields = (
        "created_at",
        "method",
        "held_out",
        "event_f1",
        "frame_f1",
        "blinks_true",
        "blinks_pred",
        "note",
    )
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(fields), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                "created_at": stamp,
                "method": row["method"],
                "held_out": row["held_out"],
                "event_f1": f"{float(row['event_f1']):.4f}",
                "frame_f1": f"{float(row['frame_f1']):.4f}",
                "blinks_true": int(row["blinks_true"]),
                "blinks_pred": int(row["blinks_pred"]),
                "note": note,
            }
        )
    destination.write_text(buffer.getvalue(), encoding="utf-8", newline="\n")


def _cache_path(data: Path, clip: str) -> Path:
    return data / "_ear" / f"{clip}.csv"


def _read_cache(path: Path) -> list[float | None]:
    ears: list[float | None] = []
    with path.open(encoding="utf-8", newline="") as handle:
        for record in csv.DictReader(handle):
            raw = record["ear"]
            ears.append(None if raw == "" else float(raw))
    return ears


def _write_cache(path: Path, ears: list[float | None]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=["frame", "ear"], lineterminator="\n")
    writer.writeheader()
    for index, ear in enumerate(ears):
        writer.writerow({"frame": index, "ear": "" if ear is None else f"{ear:.6f}"})
    path.write_text(buffer.getvalue(), encoding="utf-8", newline="\n")


def ears_from_video(path: Path) -> list[float | None]:
    """EAR per frame. The frame itself is not written anywhere."""
    from ml.fatigue import sample_from_landmarks
    from ml.uta import MODEL

    if not MODEL.is_file():
        raise ValueError(f"Face model is missing: {MODEL}")
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python.vision import (
        FaceLandmarker,
        FaceLandmarkerOptions,
        RunningMode,
    )

    options = FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(MODEL)),
        running_mode=RunningMode.VIDEO,
        num_faces=1,
    )
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"Could not open {path.name}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 0
    if fps <= 1:
        fps = 30
    ears: list[float | None] = []
    landmarker = FaceLandmarker.create_from_options(options)
    try:
        index = 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = landmarker.detect_for_video(image, int(index * 1000 / fps))
            points = None
            if result.face_landmarks:
                points = [(point.x, point.y) for point in result.face_landmarks[0]]
            ears.append(sample_from_landmarks(points, index / fps).ear)
            index += 1
            if index % 2000 == 0:
                print(f"{path.parent.name}: {index} frames", flush=True)
    finally:
        landmarker.close()
        capture.release()
    return ears


def load_people(data: Path) -> dict[str, list[Recording]]:
    by_person: dict[str, list[Recording]] = {}
    for person, clips in PEOPLE.items():
        recordings: list[Recording] = []
        for clip in clips:
            folder = data / clip
            tags = list(folder.glob("*.tag"))
            videos = list(folder.glob("*.avi"))
            if len(tags) != 1 or len(videos) != 1:
                raise ValueError(f"Clip {clip} needs one .tag and one .avi")
            labeled = read_blink_frames(tags[0])
            cache = _cache_path(data, clip)
            if cache.is_file():
                ears = _read_cache(cache)
            else:
                print(f"reading clip {clip}", flush=True)
                ears = ears_from_video(videos[0])
                _write_cache(cache, ears)
            face = sum(ear is not None for ear in ears)
            print(
                f"clip {clip}: {len(ears)} video frames, {len(labeled)} labels "
                f"from frame {labeled[0][0]}, {face} with a face",
                flush=True,
            )
            recordings.append(recording_from_frames(ears, labeled))
        by_person[person] = recordings
    return by_person


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.blink_compare")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    rows = evaluate(load_people(args.data))
    write_results(args.out, rows)
    for row in rows:
        if row["held_out"] == "mean":
            print(
                f"{row['method']} mean event F1 {float(row['event_f1']):.4f}",
                flush=True,
            )
    print(f"better method: {better_method(rows)} -> {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
