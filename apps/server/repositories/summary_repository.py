"""
Summary repository — günlük ve aralıklı ergonomi özetleri veri erişim katmanı.
SW-038: Günlük özet servisi (skor v1).
"""

from __future__ import annotations

from datetime import date, datetime, time, timezone
import uuid

from sqlalchemy.orm import Session

from models.alert import Alert
from models.daily_summary import DailySummary
from models.metric_sample import MetricSample
from models.session import WorkSession
from repositories.base import BaseRepository


class SummaryRepository(BaseRepository[DailySummary]):
    """Günlük özet, metrik ve uyarı toplamlarına erişim sağlayan repository."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, DailySummary)

    def _parse_uuid(self, val: uuid.UUID | str) -> uuid.UUID:
        if isinstance(val, str):
            return uuid.UUID(val)
        return val

    def _day_bounds_utc(self, target_date: date) -> tuple[datetime, datetime]:
        start = datetime.combine(target_date, time.min, tzinfo=timezone.utc)
        end = datetime.combine(target_date, time.max, tzinfo=timezone.utc)
        return start, end

    def get_by_user_and_date(
        self, user_id: uuid.UUID | str, target_date: date
    ) -> DailySummary | None:
        """Kullanıcının belirtilen güne ait kayıtlı özetini döner."""
        u_id = self._parse_uuid(user_id)
        return (
            self.db.query(DailySummary)
            .filter(
                DailySummary.user_id == u_id,
                DailySummary.date == target_date,
            )
            .first()
        )

    def get_day_samples(
        self, user_id: uuid.UUID | str, target_date: date
    ) -> list[MetricSample]:
        """Kullanıcının belirtilen gündeki tüm metrik örneklerini döner."""
        u_id = self._parse_uuid(user_id)
        start, end = self._day_bounds_utc(target_date)
        return (
            self.db.query(MetricSample)
            .join(WorkSession, MetricSample.session_id == WorkSession.id)
            .filter(
                WorkSession.user_id == u_id,
                MetricSample.ts >= start,
                MetricSample.ts <= end,
            )
            .all()
        )

    def count_day_alerts(self, user_id: uuid.UUID | str, target_date: date) -> int:
        """Kullanıcının belirtilen gündeki toplam uyarı sayısını döner."""
        u_id = self._parse_uuid(user_id)
        start, end = self._day_bounds_utc(target_date)
        return (
            self.db.query(Alert)
            .join(WorkSession, Alert.session_id == WorkSession.id)
            .filter(
                WorkSession.user_id == u_id,
                Alert.ts >= start,
                Alert.ts <= end,
            )
            .count()
        )

    def upsert_daily_summary(
        self,
        user_id: uuid.UUID | str,
        target_date: date,
        score: int,
        good_minutes: int,
        alert_count: int,
        avg_blink: float,
    ) -> DailySummary:
        """Günlük özeti oluşturur veya güncel değerlerle günceller."""
        u_id = self._parse_uuid(user_id)
        existing = self.get_by_user_and_date(u_id, target_date)
        if existing is not None:
            existing.score = score
            existing.good_minutes = good_minutes
            existing.alert_count = alert_count
            existing.avg_blink = avg_blink
            self.db.commit()
            self.db.refresh(existing)
            return existing

        summary = DailySummary(
            user_id=u_id,
            date=target_date,
            score=score,
            good_minutes=good_minutes,
            alert_count=alert_count,
            avg_blink=avg_blink,
        )
        return self.add(summary)

    def get_range(
        self,
        user_id: uuid.UUID | str,
        start_date: date,
        end_date: date,
    ) -> list[DailySummary]:
        """Tarih aralığındaki günlük özetleri artan tarih sırasıyla döner."""
        u_id = self._parse_uuid(user_id)
        return (
            self.db.query(DailySummary)
            .filter(
                DailySummary.user_id == u_id,
                DailySummary.date >= start_date,
                DailySummary.date <= end_date,
            )
            .order_by(DailySummary.date.asc())
            .all()
        )
