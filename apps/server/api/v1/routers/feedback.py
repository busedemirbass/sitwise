"""
Feedback router — uyarı yanlış pozitif geri bildirimi ucu (POST /feedback).
SW-037: docs/api/contract.md sözleşmesi uyarınca alert_id gövde ile alınır.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.deps import get_current_user
from api.v1.routers.alerts import (
    AlertFeedbackResponse,
    build_alert_service,
    to_feedback_response,
)
from db.session import get_db
from models.user import User

router = APIRouter(prefix="/feedback", tags=["Feedback"])


class FeedbackRequest(BaseModel):
    """Sözleşme (contract.md) uyumlu geri bildirim isteği."""

    alert_id: str = Field(..., min_length=1, description="Uyarı ID'si")
    is_false: bool


@router.post(
    "/",
    response_model=AlertFeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Uyarı geri bildirimi kaydet",
    description=(
        "Kullanıcının bir uyarıyı yanlış pozitif olarak işaretlemesini kaydeder."
    ),
)
@router.post(
    "",
    response_model=AlertFeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_feedback(
    body: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertFeedbackResponse:
    """Uyarı ID'si ve is_false bilgisini veritabanına kaydeder."""
    service = build_alert_service(db)
    feedback = service.submit_feedback(
        alert_id=body.alert_id,
        user_id=current_user.id,
        is_false=body.is_false,
    )
    return to_feedback_response(feedback)
