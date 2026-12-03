"""
Alert service — ergonomi uyarıları ve kullanıcı geri bildirim iş mantığı katmanı.
SW-037: /alerts ve /feedback uçları.
"""

from __future__ import annotations

from datetime import datetime
import uuid

from fastapi import HTTPException, status

from models.alert import Alert, AlertFeedback
from repositories.alert_repository import AlertRepository
from repositories.session_repository import SessionRepository


class AlertService:
    """Ergonomi uyarılarını oluşturan, sorgulayan ve geri bildirim alan servis."""

    def __init__(
        self,
        alert_repo: AlertRepository,
        session_repo: SessionRepository,
    ) -> None:
        self.alert_repo = alert_repo
        self.session_repo = session_repo

    def create_alert(
        self,
        session_id: uuid.UUID | str,
        user_id: uuid.UUID | str,
        ts: datetime,
        alert_type: str,
        severity: str,
    ) -> Alert:
        """Oturum doğrulaması yaparak yeni bir uyarı oluşturur."""
        session = self.session_repo.get_by_id_and_user(
            session_id=session_id, user_id=user_id
        )
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Oturum bulunamadı veya erişim yetkiniz yok.",
            )

        return self.alert_repo.create_alert(
            session_id=session.id,
            ts=ts,
            alert_type=alert_type,
            severity=severity,
        )

    def get_user_alerts(
        self,
        user_id: uuid.UUID | str,
        session_id: uuid.UUID | str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Alert], int]:
        """Kullanıcının uyarılarını döner; session_id verilirse sahipliği doğrular."""
        if session_id is not None:
            session = self.session_repo.get_by_id_and_user(
                session_id=session_id, user_id=user_id
            )
            if session is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Oturum bulunamadı veya erişim yetkiniz yok.",
                )

        return self.alert_repo.get_user_alerts(
            user_id=user_id,
            session_id=session_id,
            limit=limit,
            offset=offset,
        )

    def get_alert(
        self,
        alert_id: uuid.UUID | str,
        user_id: uuid.UUID | str,
    ) -> Alert:
        """Kullanıcıya ait tek bir uyarıyı döner."""
        alert = self.alert_repo.get_by_id_and_user(alert_id=alert_id, user_id=user_id)
        if alert is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Uyarı bulunamadı veya erişim yetkiniz yok.",
            )
        return alert

    def submit_feedback(
        self,
        alert_id: uuid.UUID | str,
        user_id: uuid.UUID | str,
        is_false: bool,
    ) -> AlertFeedback:
        """Uyarı sahipliğini doğrulayarak yanlış pozitif geri bildirimini kaydeder."""
        alert = self.alert_repo.get_by_id_and_user(alert_id=alert_id, user_id=user_id)
        if alert is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Uyarı bulunamadı veya erişim yetkiniz yok.",
            )
        return self.alert_repo.save_feedback(alert_id=alert.id, is_false=is_false)
