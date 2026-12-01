"""Read one video into minute rows. Frames are not written to disk.

The face model is the file shipped in ml/vendor. The script does not
download it.

    python -m ml.uta video.mp4 --subject 04 --level 0 --out ml/results/uta_minutes.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from io import StringIO
from pathlib import Path

from ml.fatigue import Sample, minute_rows, sample_from_landmarks

MODEL = Path(__file__).resolve().parent / "vendor" / "face_landmarker.task"
FIELDS = (
    "subject",
    "level",
    "minute",
    "t_start_s",
    "duration_s",
    "blinks",
    "perclos",
    "yawns",
    "mean_mar",
    "head_motion",
    "frames",
    "frames_with_face",
)
_FLOATS = ("t_start_s", "duration_s", "perclos", "mean_mar", "head_motion")


def samples_from_video(path: Path, model: Path = MODEL) -> list[Sample]:
    if not model.is_file():
        raise ValueError(f"Face model is missing: {model}")
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python.vision import (
        FaceLandmarker,
        FaceLandmarkerOptions,
        RunningMode,
    )

    options = FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model)),
        running_mode=RunningMode.VIDEO,
        num_faces=1,
    )
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"Could not open {path.name}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 0
    if fps <= 1:
        fps = 30
    samples: list[Sample] = []
    landmarker = FaceLandmarker.create_from_options(options)
    try:
        index = 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            timestamp_ms = int(index * 1000 / fps)
            result = landmarker.detect_for_video(image, timestamp_ms)
            points = None
            if result.face_landmarks:
                points = [(point.x, point.y) for point in result.face_landmarks[0]]
            samples.append(sample_from_landmarks(points, index / fps))
            index += 1
    finally:
        landmarker.close()
        capture.release()
    return samples


def write_rows(
    destination: Path,
    subject: str,
    level: str,
    rows: list[dict[str, float | int]],
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    write_header = not destination.exists() or destination.stat().st_size == 0
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(FIELDS), lineterminator="\n")
    if write_header:
        writer.writeheader()
    for row in rows:
        record = {"subject": subject, "level": level}
        for key, value in row.items():
            if key in _FLOATS:
                record[key] = f"{float(value):.4f}"
            else:
                record[key] = str(int(value))
        writer.writerow(record)
    with destination.open("a", newline="") as handle:
        handle.write(buffer.getvalue())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.uta")
    parser.add_argument("video", type=Path)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--level", required=True, choices=("0", "10"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        rows = minute_rows(samples_from_video(args.video))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    write_rows(args.out, args.subject, args.level, rows)
    print(f"{args.subject} level {args.level}: {len(rows)} minute rows -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
