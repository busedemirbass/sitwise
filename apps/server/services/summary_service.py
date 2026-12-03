"""
Summary service — günlük ergonomi skoru (v1) hesaplama ve özet rapor servisi.
SW-038: Günlük özet servisi (skor v1).
"""

from __future__ import annotations

from datetime import date
import uuid

from fastapi import HTTPException, status

from models.daily_summary import DailySummary
from repositories.summary_repository import SummaryRepository

GOOD_STATES = frozenset({"ok", "good"})
SAMPLE_INTERVAL_SECONDS = 10
ALERT_PENALTY_PER_ITEM = 3
MAX_ALERT_PENALTY = 30
MIN_HEALTHY_BLINK_RATE = 10.0
MAX_BLINK_PENALTY = 10


def compute_daily_score(
    total_samples: int,
    good_samples: int,
    alert_count: int,
    avg_blink: float,
) -> int:
    """
    Skor v1 [0-100]:
    - Veri yoksa 0 döner.
    - Duruş oranı: (good_samples / total_samples) * 100
    - Uyarı cezası: uyarı başına -3 puan (en fazla -30)
    - Düşük göz kırpma cezası: avg_blink < 10 ise eksik başına -1 (en fazla -10)
    """
    if total_samples <= 0:
        return 0

    posture_score = (good_samples / total_samples) * 100.0
    alert_penalty = min(MAX_ALERT_PENALTY, max(0, alert_count) * ALERT_PENALTY_PER_ITEM)
    blink_penalty = 0.0
    if avg_blink < MIN_HEALTHY_BLINK_RATE:
        blink_penalty = min(
            MAX_BLINK_PENALTY, max(0.0, MIN_HEALTHY_BLINK_RATE - avg_blink)
        )

    raw_score = round(posture_score - alert_penalty - blink_penalty)
    return max(0, min(100, int(raw_score)))


class SummaryService:
    """Günlük ve tarih aralığı ergonomi özetlerini hesaplayan servis."""

    def __init__(self, summary_repo: SummaryRepository) -> None:
        self.summary_repo = summary_repo

    def daily(self, user_id: uuid.UUID | str, target_date: date) -> DailySummary:
        """Belirtilen tarih için günlük özeti hesaplar, kaydeder ve döner."""
        samples = self.summary_repo.get_day_samples(
            user_id=user_id, target_date=target_date
        )
        alert_count = self.summary_repo.count_day_alerts(
            user_id=user_id, target_date=target_date
        )

        total_samples = len(samples)
        good_samples = sum(
            1 for s in samples if (s.state or "").strip().lower() in GOOD_STATES
        )
        good_minutes = round((good_samples * SAMPLE_INTERVAL_SECONDS) / 60)

        if total_samples > 0:
            raw_blink = sum(s.blinks_per_min for s in samples) / total_samples
            avg_blink = round(max(0.0, min(60.0, raw_blink)), 2)
        else:
            avg_blink = 0.0

        score = compute_daily_score(
            total_samples=total_samples,
            good_samples=good_samples,
            alert_count=alert_count,
            avg_blink=avg_blink,
        )

        return self.summary_repo.upsert_daily_summary(
            user_id=user_id,
            target_date=target_date,
            score=score,
            good_minutes=good_minutes,
            alert_count=alert_count,
            avg_blink=avg_blink,
        )

    def range(
        self,
        user_id: uuid.UUID | str,
        start_date: date,
        end_date: date,
    ) -> tuple[list[DailySummary], int]:
        """Tarih aralığındaki kayıtlı günlük özetleri döner."""
        if start_date > end_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Başlangıç tarihi bitiş tarihinden büyük olamaz.",
            )
        summaries = self.summary_repo.get_range(
            user_id=user_id,
            start_date=start_date,
            end_date=end_date,
        )
        return summaries, len(summaries)
