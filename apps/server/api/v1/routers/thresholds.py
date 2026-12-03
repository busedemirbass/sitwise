"""
Thresholds router — kullanıcı kişisel eşik değerleri ve öğrenen eşik uçları.
SW-015 / SW-046: OpenAPI spesifikasyonu v1 ve yanlış uyarılara göre eşik kaydırma.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.deps import get_current_user
from db.session import get_db
from models.threshold import UserThreshold
from models.user import User
from repositories.threshold_repository import ThresholdRepository
from services.threshold_service import ThresholdService

router = APIRouter(prefix="/thresholds", tags=["Thresholds"])

MetricName = Literal["neck_ratio", "shoulder_tilt", "distance_cm", "blinks_per_min"]


# ---------------------------------------------------------------------------
# Request / Response şemaları
# ---------------------------------------------------------------------------


class ThresholdResponse(BaseModel):
    """Tek eşik değeri yanıtı."""

    id: str
    user_id: str
    metric: str
    value: float
    updated_at: datetime


class ThresholdListResponse(BaseModel):
    """Eşik değerleri listesi yanıtı."""

    thresholds: list[ThresholdResponse]


class ThresholdUpsertRequest(BaseModel):
    """Eşik değeri oluşturma / güncelleme isteği."""

    metric: MetricName = Field(
        ...,
        description=(
            "Metrik adı: 'neck_ratio' | 'shoulder_tilt' | "
            "'distance_cm' | 'blinks_per_min'"
        ),
    )
    value: float = Field(..., description="Yeni eşik değeri")


class AdaptThresholdRequest(BaseModel):
    """Yanlış uyarılara göre eşik uyarlama isteği."""

    metric: MetricName | None = None
    alert_type: str | None = None


class AdaptThresholdResponse(BaseModel):
    """Öğrenen eşik güncelleme yanıtı."""

    adapted: bool
    false_alert_count: int
    threshold: ThresholdResponse | None = None


def _to_response(entity: UserThreshold) -> ThresholdResponse:
    return ThresholdResponse(
        id=str(entity.id),
        user_id=str(entity.user_id),
        metric=entity.metric,
        value=entity.value,
        updated_at=entity.updated_at,
    )


# ---------------------------------------------------------------------------
# Uç noktalar
# ---------------------------------------------------------------------------


@router.get(
    "/",
    response_model=ThresholdListResponse,
    summary="Eşik değerleri listesi",
    description="Kullanıcının tüm kişisel eşik değerlerini döner.",
)
def list_thresholds(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThresholdListResponse:
    """Tüm kullanıcı eşiklerini döner."""
    service = ThresholdService(ThresholdRepository(db))
    items = service.list_thresholds(current_user.id)
    return ThresholdListResponse(thresholds=[_to_response(item) for item in items])


@router.put(
    "/",
    response_model=ThresholdResponse,
    summary="Eşik değeri oluştur veya güncelle",
    description="Belirtilen metrik için eşik değerini ayarlar (upsert).",
)
def upsert_threshold(
    body: ThresholdUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThresholdResponse:
    """Metrik eşiğini oluşturur ya da mevcut değeri günceller."""
    service = ThresholdService(ThresholdRepository(db))
    item = service.upsert_threshold(
        user_id=current_user.id,
        metric=body.metric,
        value=body.value,
    )
    return _to_response(item)


@router.post(
    "/adapt",
    response_model=AdaptThresholdResponse,
    summary="Yanlış uyarılara göre eşik uyarla",
    description=(
        "Kullanıcının yanlış uyarı geri bildirimlerini sayar; 3 yanlış uyarıda "
        "ilgili metrik eşiğini kaydırır."
    ),
)
def adapt_threshold(
    body: AdaptThresholdRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AdaptThresholdResponse:
    """Yanlış uyarı sayısına göre karar eşiğini uyarlar."""
    service = ThresholdService(ThresholdRepository(db))
    if body.metric is not None:
        adapted, count, item = service.adapt_for_metric(
            user_id=current_user.id, metric=body.metric
        )
    elif body.alert_type is not None:
        adapted, count, item = service.adapt_for_alert_type(
            user_id=current_user.id, alert_type=body.alert_type
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="metric veya alert_type alanlarından biri gereklidir.",
        )

    return AdaptThresholdResponse(
        adapted=adapted,
        false_alert_count=count,
        threshold=_to_response(item) if item is not None else None,
    )


@router.delete(
    "/{metric}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eşik değeri sil",
    description=(
        "Belirtilen metriğin eşik değerini kaldırır; sistem varsayılanına döner."
    ),
)
def delete_threshold(
    metric: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Kullanıcıya özel eşik değerini siler."""
    service = ThresholdService(ThresholdRepository(db))
    service.delete_threshold(user_id=current_user.id, metric=metric)
