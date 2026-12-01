"""
Alerts router — ergonomi uyarıları oluşturma, listeleme ve geri bildirim uçları.
SW-015 / SW-037: OpenAPI spesifikasyonu v1 ve docs/api/contract.md.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.deps import get_current_user
from db.session import get_db
from models.alert import Alert, AlertFeedback
from models.user import User
from repositories.alert_repository import AlertRepository
from repositories.session_repository import SessionRepository
from services.alert_service import AlertService

router = APIRouter(prefix="/alerts", tags=["Alerts"])

AlertType = Literal["neck", "shoulder", "distance", "blink", "posture", "eye_fatigue"]
AlertSeverity = Literal["info", "warn", "low", "medium", "high"]


# ---------------------------------------------------------------------------
# Request / Response şemaları
# ---------------------------------------------------------------------------


class CreateAlertRequest(BaseModel):
    """Yeni ergonomi uyarısı oluşturma isteği."""

    session_id: str = Field(..., min_length=1, description="Oturum ID'si")
    ts: datetime = Field(..., description="Uyarı zaman damgası (UTC)")
    type: AlertType = Field(
        ...,
        description="Uyarı türü: neck | shoulder | distance | blink",
    )
    severity: AlertSeverity = Field(
        ...,
        description="Uyarı şiddeti: info | warn",
    )


class AlertResponse(BaseModel):
    """Tek bir uyarı yanıtı."""

    id: str
    alert_id: str
    session_id: str
    ts: datetime
    type: str
    severity: str


class AlertListResponse(BaseModel):
    """Uyarı listesi yanıtı."""

    alerts: list[AlertResponse]
    total: int


class AlertFeedbackRequest(BaseModel):
    """Kullanıcı uyarı geri bildirimi."""

    is_false: bool


class AlertFeedbackResponse(BaseModel):
    """Geri bildirim kayıt yanıtı."""

    id: str
    alert_id: str
    is_false: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------


def build_alert_service(db: Session) -> AlertService:
    """AlertService örneği oluşturur."""
    return AlertService(
        alert_repo=AlertRepository(db),
        session_repo=SessionRepository(db),
    )


def to_alert_response(alert: Alert) -> AlertResponse:
    """Alert ORM modelini API yanıt şemasına dönüştürür."""
    alert_id_str = str(alert.id)
    return AlertResponse(
        id=alert_id_str,
        alert_id=alert_id_str,
        session_id=str(alert.session_id),
        ts=alert.ts,
        type=alert.type,
        severity=alert.severity,
    )


def to_feedback_response(feedback: AlertFeedback) -> AlertFeedbackResponse:
    """AlertFeedback ORM modelini API yanıt şemasına dönüştürür."""
    return AlertFeedbackResponse(
        id=str(feedback.id),
        alert_id=str(feedback.alert_id),
        is_false=feedback.is_false,
        created_at=feedback.created_at,
    )


# ---------------------------------------------------------------------------
# Uç noktalar
# ---------------------------------------------------------------------------


@router.post(
    "/",
    response_model=AlertResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni uyarı kaydet",
    description="İstemciden gelen ergonomi uyarısını veritabanına kaydeder.",
)
@router.post(
    "",
    response_model=AlertResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_alert(
    body: CreateAlertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertResponse:
    """Belirtilen oturum için yeni bir ergonomi uyarısı kaydeder."""
    service = build_alert_service(db)
    alert = service.create_alert(
        session_id=body.session_id,
        user_id=current_user.id,
        ts=body.ts,
        alert_type=body.type,
        severity=body.severity,
    )
    return to_alert_response(alert)


@router.get(
    "/",
    response_model=AlertListResponse,
    summary="Uyarı listesi",
    description=(
        "Giriş yapan kullanıcının uyarılarını döner; isteğe bağlı oturum filtresi."
    ),
)
def list_alerts(
    session_id: str | None = Query(None, description="Filtre: oturum ID'si"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertListResponse:
    """Kullanıcıya ait ergonomi uyarılarını listeler."""
    service = build_alert_service(db)
    alerts, total = service.get_user_alerts(
        user_id=current_user.id,
        session_id=session_id,
        limit=limit,
        offset=offset,
    )
    return AlertListResponse(
        alerts=[to_alert_response(a) for a in alerts],
        total=total,
    )


@router.get(
    "/{alert_id}",
    response_model=AlertResponse,
    summary="Tek uyarı detayı",
    description="Belirtilen uyarının ayrıntılarını döner.",
)
def get_alert(
    alert_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertResponse:
    """Tek bir uyarının bilgilerini döner."""
    service = build_alert_service(db)
    alert = service.get_alert(alert_id=alert_id, user_id=current_user.id)
    return to_alert_response(alert)


@router.post(
    "/{alert_id}/feedback",
    response_model=AlertFeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Uyarıya geri bildirim ver",
    description="Kullanıcı uyarının yanlış pozitif olup olmadığını bildirir.",
)
def submit_feedback(
    alert_id: str,
    body: AlertFeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertFeedbackResponse:
    """Uyarı için is_false geri bildirimini kaydeder."""
    service = build_alert_service(db)
    feedback = service.submit_feedback(
        alert_id=alert_id,
        user_id=current_user.id,
        is_false=body.is_false,
    )
    return to_feedback_response(feedback)
