"""System Usability Scale (SUS) scorer for volunteer tests (SW-049)."""

from __future__ import annotations

SUS_ITEM_COUNT = 10


def compute_sus_score(responses: list[int]) -> float:
    """Compute a 0-100 SUS score from 10 Likert responses in range [1, 5]."""
    if len(responses) != SUS_ITEM_COUNT:
        raise ValueError(f"Expected {SUS_ITEM_COUNT} SUS items, got {len(responses)}.")
    for idx, val in enumerate(responses, start=1):
        is_valid_int = isinstance(val, int) and not isinstance(val, bool)
        if not is_valid_int or not (1 <= val <= 5):
            raise ValueError(f"SUS item {idx} must be an integer between 1 and 5.")

    total = 0
    for idx, val in enumerate(responses, start=1):
        if idx % 2 == 1:
            total += val - 1
        else:
            total += 5 - val
    return total * 2.5


def summarize_sus(scores: list[float]) -> dict[str, float]:
    """Return count, mean, min, and max for a non-empty list of SUS scores."""
    if not scores:
        raise ValueError("At least one SUS score is required.")
    return {
        "count": float(len(scores)),
        "mean": round(sum(scores) / len(scores), 2),
        "min": min(scores),
        "max": max(scores),
    }
