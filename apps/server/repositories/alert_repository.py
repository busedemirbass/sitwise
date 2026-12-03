"""
Alert repository — ergonomi uyarıları ve geri bildirim veri erişim katmanı.
SW-037: /alerts ve /feedback uçları (docs/uml/class-server.md referans alınmıştır).
"""

from __future__ import annotations

from datetime import datetime
import uuid

from sqlalchemy.orm import Session

from models.alert import Alert, AlertFeedback
from models.session import WorkSession
from repositories.base import BaseRepository


class AlertRepository(BaseRepository[Alert]):
    """Ergonomi uyarılarına ve geri bildirimlere erişim sağlayan repository sınıfı."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Alert)

    def _parse_uuid(self, val: uuid.UUID | str) -> uuid.UUID:
        if isinstance(val, str):
            return uuid.UUID(val)
        return val

    def create_alert(
        self,
        session_id: uuid.UUID | str,
        ts: datetime,
        alert_type: str,
        severity: str,
    ) -> Alert:
        """Yeni bir ergonomi uyarısı oluşturur ve veritabanına kaydeder."""
        alert = Alert(
            session_id=self._parse_uuid(session_id),
            ts=ts,
            type=alert_type,
            severity=severity,
        )
        return self.add(alert)

    def get_by_id_and_user(
        self, alert_id: uuid.UUID | str, user_id: uuid.UUID | str
    ) -> Alert | None:
        """Belirtilen kullanıcıya ait tek bir uyarıyı döner."""
        try:
            a_id = self._parse_uuid(alert_id)
            u_id = self._parse_uuid(user_id)
        except (ValueError, AttributeError):
            return None

        return (
            self.db.query(Alert)
            .join(WorkSession, Alert.session_id == WorkSession.id)
            .filter(Alert.id == a_id, WorkSession.user_id == u_id)
            .first()
        )

    def get_user_alerts(
        self,
        user_id: uuid.UUID | str,
        session_id: uuid.UUID | str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Alert], int]:
        """Kullanıcıya ait uyarıları listeler; isteğe bağlı oturum filtresi uygular."""
        try:
            u_id = self._parse_uuid(user_id)
            s_id = self._parse_uuid(session_id) if session_id is not None else None
        except (ValueError, AttributeError):
            return [], 0

        query = (
            self.db.query(Alert)
            .join(WorkSession, Alert.session_id == WorkSession.id)
            .filter(WorkSession.user_id == u_id)
        )
        if s_id is not None:
            query = query.filter(Alert.session_id == s_id)

        total = query.count()
        alerts = query.order_by(Alert.ts.desc()).offset(offset).limit(limit).all()
        return alerts, total

    def save_feedback(self, alert_id: uuid.UUID | str, is_false: bool) -> AlertFeedback:
        """Uyarı için yanlış pozitif geri bildirimini kaydeder veya günceller."""
        a_id = self._parse_uuid(alert_id)
        existing = (
            self.db.query(AlertFeedback).filter(AlertFeedback.alert_id == a_id).first()
        )
        if existing is not None:
            existing.is_false = is_false
            self.db.commit()
            self.db.refresh(existing)
            return existing

        feedback = AlertFeedback(alert_id=a_id, is_false=is_false)
        self.db.add(feedback)
        self.db.commit()
        self.db.refresh(feedback)
        return feedback
