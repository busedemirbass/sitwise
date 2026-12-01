"""Minute rows for fatigue. No video is read here.

A blink matches the desktop counter: the eye was below 0.2 and then rises.
PERCLOS is the share of frames in which the eye is at least 80% closed,
compared with that video's own open eye. A yawn is a mouth opening that
stays wide for at least half a second. Head motion is how far the nose
moves, per second.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

EAR_BLINK = 0.2
CLOSED_REMAINING = 0.2
YAWN_MAR = 0.6
YAWN_MIN_S = 0.5
MAX_STEP_S = 0.5

LEFT_EYE = (33, 160, 158, 133, 153, 144)
RIGHT_EYE = (362, 385, 387, 263, 373, 380)
MOUTH_TOP = 13
MOUTH_BOTTOM = 14
MOUTH_LEFT = 78
MOUTH_RIGHT = 308
NOSE = 1


@dataclass(frozen=True)
class Sample:
    t_s: float
    ear: float | None
    mar: float | None
    nose_x: float | None
    nose_y: float | None


def sample_from_landmarks(
    points: list[tuple[float, float]] | None,
    t_s: float,
) -> Sample:
    if not points:
        return Sample(t_s, None, None, None, None)
    return Sample(
        t_s,
        _ear(points),
        _mar(points),
        _coord(points, NOSE, 0),
        _coord(points, NOSE, 1),
    )


def minute_rows(samples: list[Sample]) -> list[dict[str, float | int]]:
    """One row per started minute. Times are seconds from the first frame."""
    if not samples:
        raise ValueError("The video produced no frames.")
    ordered = sorted(samples, key=lambda sample: sample.t_s)
    origin = ordered[0].t_s
    shifted = [
        Sample(
            sample.t_s - origin, sample.ear, sample.mar, sample.nose_x, sample.nose_y
        )
        for sample in ordered
    ]
    ears = [sample.ear for sample in shifted if sample.ear is not None]
    open_ear = _percentile(ears, 80) if ears else 0.0
    blinks = _blink_times(shifted)
    yawns = _yawn_times(shifted)
    last_minute = int(shifted[-1].t_s // 60)
    rows: list[dict[str, float | int]] = []
    for minute in range(last_minute + 1):
        bucket = [sample for sample in shifted if int(sample.t_s // 60) == minute]
        if not bucket:
            continue
        face = [sample for sample in bucket if sample.ear is not None]
        closed = [
            sample
            for sample in face
            if sample.ear is not None and sample.ear <= CLOSED_REMAINING * open_ear
        ]
        mars = [sample.mar for sample in bucket if sample.mar is not None]
        end = 60.0 * (minute + 1)
        duration = min(60.0, shifted[-1].t_s - 60.0 * minute)
        if minute < last_minute:
            duration = 60.0
        rows.append(
            {
                "minute": minute,
                "t_start_s": 60.0 * minute,
                "duration_s": duration if duration > 0 else end - bucket[0].t_s,
                "blinks": sum(
                    1 for at in blinks if minute * 60 <= at < (minute + 1) * 60
                ),
                "perclos": (len(closed) / len(face)) if face else 0.0,
                "yawns": sum(
                    1 for at in yawns if minute * 60 <= at < (minute + 1) * 60
                ),
                "mean_mar": (sum(mars) / len(mars)) if mars else 0.0,
                "head_motion": _head_motion(shifted, minute),
                "frames": len(bucket),
                "frames_with_face": len(face),
            }
        )
    return rows


def _ear(points: list[tuple[float, float]]) -> float | None:
    ears = [
        value
        for value in (_ear_of(points, LEFT_EYE), _ear_of(points, RIGHT_EYE))
        if value is not None
    ]
    if not ears:
        return None
    return sum(ears) / len(ears)


def _ear_of(
    points: list[tuple[float, float]], indices: tuple[int, ...]
) -> float | None:
    if any(index >= len(points) for index in indices):
        return None
    p1, p2, p3, p4, p5, p6 = (points[index] for index in indices)
    horizontal = _distance(p1, p4)
    if horizontal < 1e-4:
        return None
    return (_distance(p2, p6) + _distance(p3, p5)) / (2 * horizontal)


def _mar(points: list[tuple[float, float]]) -> float | None:
    needed = (MOUTH_TOP, MOUTH_BOTTOM, MOUTH_LEFT, MOUTH_RIGHT)
    if any(index >= len(points) for index in needed):
        return None
    width = _distance(points[MOUTH_LEFT], points[MOUTH_RIGHT])
    if width < 1e-4:
        return None
    return _distance(points[MOUTH_TOP], points[MOUTH_BOTTOM]) / width


def _coord(points: list[tuple[float, float]], index: int, axis: int) -> float | None:
    if index >= len(points):
        return None
    return points[index][axis]


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _percentile(values: list[float], percent: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * percent / 100
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def _blink_times(samples: list[Sample]) -> list[float]:
    closed = False
    times: list[float] = []
    for sample in samples:
        if sample.ear is None:
            continue
        now_closed = sample.ear < EAR_BLINK
        if closed and not now_closed:
            times.append(sample.t_s)
        closed = now_closed
    return times


def _yawn_times(samples: list[Sample]) -> list[float]:
    start: float | None = None
    times: list[float] = []
    for sample in samples:
        wide = sample.mar is not None and sample.mar >= YAWN_MAR
        if wide and start is None:
            start = sample.t_s
        if not wide and start is not None:
            if sample.t_s - start >= YAWN_MIN_S:
                times.append(start)
            start = None
    if start is not None and samples[-1].t_s - start >= YAWN_MIN_S:
        times.append(start)
    return times


def _head_motion(samples: list[Sample], minute: int) -> float:
    speeds: list[float] = []
    for previous, current in zip(samples, samples[1:], strict=False):
        if int(current.t_s // 60) != minute:
            continue
        if None in (previous.nose_x, previous.nose_y, current.nose_x, current.nose_y):
            continue
        step = current.t_s - previous.t_s
        if step <= 0 or step > MAX_STEP_S:
            continue
        moved = math.hypot(
            float(current.nose_x) - float(previous.nose_x),
            float(current.nose_y) - float(previous.nose_y),
        )
        speeds.append(moved / step)
    if not speeds:
        return 0.0
    return sum(speeds) / len(speeds)
