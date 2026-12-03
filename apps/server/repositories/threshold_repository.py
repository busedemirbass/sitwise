"""
Threshold repository — kullanıcıya özgü eşik değerleri ve yanlış uyarı sayımı.
SW-046: Öğrenen eşik (yanlış uyarılara göre karar eşiğini kaydırma).
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from models.alert import Alert, AlertFeedback
from models.session import WorkSession
from models.threshold import UserThreshold
from repositories.base import BaseRepository


class ThresholdRepository(BaseRepository[UserThreshold]):
    """Kullanıcı eşik değerleri ve yanlış uyarı geri bildirimleri repository'si."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, UserThreshold)

    def _parse_uuid(self, val: uuid.UUID | str) -> uuid.UUID:
        if isinstance(val, str):
            return uuid.UUID(val)
        return val

    def list_by_user(self, user_id: uuid.UUID | str) -> list[UserThreshold]:
        """Kullanıcının tüm kişisel eşik değerlerini döner."""
        u_id = self._parse_uuid(user_id)
        return (
            self.db.query(UserThreshold)
            .filter(UserThreshold.user_id == u_id)
            .order_by(UserThreshold.metric.asc())
            .all()
        )

    def get_by_user_and_metric(
        self, user_id: uuid.UUID | str, metric: str
    ) -> UserThreshold | None:
        """Kullanıcının belirtilen metriğe ait eşik değerini döner."""
        u_id = self._parse_uuid(user_id)
        return (
            self.db.query(UserThreshold)
            .filter(
                UserThreshold.user_id == u_id,
                UserThreshold.metric == metric,
            )
            .first()
        )

    def upsert(
        self, user_id: uuid.UUID | str, metric: str, value: float
    ) -> UserThreshold:
        """Eşik değerini oluşturur veya mevcut kaydı günceller."""
        u_id = self._parse_uuid(user_id)
        existing = self.get_by_user_and_metric(u_id, metric)
        if existing is not None:
            existing.value = value
            self.db.commit()
            self.db.refresh(existing)
            return existing

        entity = UserThreshold(user_id=u_id, metric=metric, value=value)
        return self.add(entity)

    def delete_by_user_and_metric(self, user_id: uuid.UUID | str, metric: str) -> bool:
        """Kullanıcının belirtilen metrik eşiğini siler; varsa True döner."""
        existing = self.get_by_user_and_metric(user_id, metric)
        if existing is None:
            return False
        self.db.delete(existing)
        self.db.commit()
        return True

    def count_false_alerts(
        self, user_id: uuid.UUID | str, alert_types: tuple[str, ...]
    ) -> int:
        """Kullanıcının belirli uyarı türleri için işaretlediği yanlış uyarı sayısı."""
        u_id = self._parse_uuid(user_id)
        return (
            self.db.query(AlertFeedback)
            .join(Alert, AlertFeedback.alert_id == Alert.id)
            .join(WorkSession, Alert.session_id == WorkSession.id)
            .filter(
                WorkSession.user_id == u_id,
                AlertFeedback.is_false.is_(True),
                Alert.type.in_(alert_types),
            )
            .count()
        )
