"""
Summaries router — günlük ve aralıklı özet rapor uçları.
SW-015 / SW-038: OpenAPI spesifikasyonu v1 ve günlük özet servisi (skor v1).
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import get_current_user
from db.session import get_db
from models.daily_summary import DailySummary
from models.user import User
from repositories.summary_repository import SummaryRepository
from services.summary_service import SummaryService

router = APIRouter(prefix="/summaries", tags=["Summaries"])


# ---------------------------------------------------------------------------
# Request / Response şemaları
# ---------------------------------------------------------------------------


class DailySummaryResponse(BaseModel):
    """Günlük özet yanıtı."""

    id: str
    user_id: str
    date: date
    score: int
    good_minutes: int
    alert_count: int
    avg_blink: float


class SummaryRangeResponse(BaseModel):
    """Tarih aralığı özet listesi yanıtı."""

    summaries: list[DailySummaryResponse]
    total: int


def _to_response(summary: DailySummary) -> DailySummaryResponse:
    return DailySummaryResponse(
        id=str(summary.id),
        user_id=str(summary.user_id),
        date=summary.date,
        score=summary.score,
        good_minutes=summary.good_minutes,
        alert_count=summary.alert_count,
        avg_blink=summary.avg_blink,
    )


# ---------------------------------------------------------------------------
# Uç noktalar
# ---------------------------------------------------------------------------


@router.get(
    "/daily",
    response_model=DailySummaryResponse,
    summary="Günlük özet",
    description=(
        "Belirtilen tarihe ait ergonomi özet puanını ve istatistiklerini döner."
    ),
)
def daily_summary(
    target_date: date = Query(
        ..., alias="date", description="Özet tarihi (YYYY-MM-DD)"
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DailySummaryResponse:
    """Tek günlük ergonomi özetini hesaplar ve döner."""
    service = SummaryService(SummaryRepository(db))
    summary = service.daily(user_id=current_user.id, target_date=target_date)
    return _to_response(summary)


@router.get(
    "/range",
    response_model=SummaryRangeResponse,
    summary="Tarih aralığı özeti",
    description="Belirtilen tarih aralığındaki günlük özetlerin listesini döner.",
)
def range_summary(
    start: date = Query(..., description="Başlangıç tarihi (YYYY-MM-DD)"),
    end: date = Query(..., description="Bitiş tarihi (YYYY-MM-DD)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryRangeResponse:
    """Tarih aralığındaki tüm günlük özetleri döner."""
    service = SummaryService(SummaryRepository(db))
    summaries, total = service.range(
        user_id=current_user.id,
        start_date=start,
        end_date=end,
    )
    return SummaryRangeResponse(
        summaries=[_to_response(s) for s in summaries],
        total=total,
    )
