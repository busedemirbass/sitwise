"""
Threshold service — kullanıcı eşik değerleri ve öğrenen eşik mantığı.
SW-046: Her 3 yanlış uyarı geri bildiriminden sonra karar eşiğini kaydırır.
"""

from __future__ import annotations

from typing import TypedDict
import uuid

from fastapi import HTTPException, status

from models.threshold import UserThreshold
from repositories.threshold_repository import ThresholdRepository

FALSE_ALERT_TRIGGER_COUNT = 3


class MetricRule(TypedDict):
    alert_types: tuple[str, ...]
    default: float
    step: float
    min: float
    max: float


METRIC_RULES: dict[str, MetricRule] = {
    "neck_ratio": {
        "alert_types": ("neck", "posture"),
        "default": 0.45,
        "step": 0.03,
        "min": 0.25,
        "max": 0.90,
    },
    "shoulder_tilt": {
        "alert_types": ("shoulder",),
        "default": 10.0,
        "step": 1.5,
        "min": 3.0,
        "max": 30.0,
    },
    "distance_cm": {
        "alert_types": ("distance",),
        "default": 45.0,
        "step": -3.0,
        "min": 25.0,
        "max": 80.0,
    },
    "blinks_per_min": {
        "alert_types": ("blink", "eye_fatigue"),
        "default": 12.0,
        "step": -1.0,
        "min": 5.0,
        "max": 25.0,
    },
}

ALERT_TYPE_TO_METRIC: dict[str, str] = {
    alert_type: metric
    for metric, rule in METRIC_RULES.items()
    for alert_type in rule["alert_types"]
}


def compute_adapted_threshold(
    metric: str,
    false_alert_count: int,
    current_value: float | None = None,
) -> tuple[float, bool]:
    """
    Yanlış uyarı sayısına göre yeni eşik değerini ve değişim olup olmadığını döner.
    İlk 3 yanlış uyarıya ulaşılana kadar eşik değişmez (adapted=False).
    """
    rule = METRIC_RULES.get(metric)
    if rule is None:
        raise ValueError(f"Desteklenmeyen metrik: {metric}")

    steps = max(0, false_alert_count) // FALSE_ALERT_TRIGGER_COUNT
    baseline = rule["default"] if current_value is None else current_value
    if steps == 0:
        return baseline, False

    target = rule["default"] + steps * rule["step"]
    clamped = round(max(rule["min"], min(rule["max"], target)), 4)
    changed = current_value is None or abs(clamped - current_value) > 1e-6
    return clamped, changed


class ThresholdService:
    """Kişisel eşik değerlerini yöneten ve yanlış uyarılara göre uyarlayan servis."""

    def __init__(self, threshold_repo: ThresholdRepository) -> None:
        self.threshold_repo = threshold_repo

    def list_thresholds(self, user_id: uuid.UUID | str) -> list[UserThreshold]:
        """Kullanıcının tüm kişisel eşiklerini listeler."""
        return self.threshold_repo.list_by_user(user_id)

    def upsert_threshold(
        self, user_id: uuid.UUID | str, metric: str, value: float
    ) -> UserThreshold:
        """Belirtilen metrik için eşik değerini kaydeder."""
        if metric not in METRIC_RULES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Geçersiz metrik adı: {metric}",
            )
        return self.threshold_repo.upsert(user_id=user_id, metric=metric, value=value)

    def delete_threshold(self, user_id: uuid.UUID | str, metric: str) -> None:
        """Kullanıcıya özel eşiği siler; yoksa 404 döner."""
        deleted = self.threshold_repo.delete_by_user_and_metric(
            user_id=user_id, metric=metric
        )
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Eşik değeri bulunamadı.",
            )

    def adapt_for_metric(
        self, user_id: uuid.UUID | str, metric: str
    ) -> tuple[bool, int, UserThreshold | None]:
        """
        Yanlış uyarıları sayar; 3 ve katlarına ulaşıldığında eşiği kaydırıp DB'ye yazar.
        """
        rule = METRIC_RULES.get(metric)
        if rule is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Geçersiz metrik adı: {metric}",
            )

        false_count = self.threshold_repo.count_false_alerts(
            user_id=user_id,
            alert_types=rule["alert_types"],
        )
        existing = self.threshold_repo.get_by_user_and_metric(
            user_id=user_id, metric=metric
        )
        current_val = existing.value if existing is not None else None
        new_val, changed = compute_adapted_threshold(
            metric=metric,
            false_alert_count=false_count,
            current_value=current_val,
        )
        if not changed:
            return False, false_count, existing

        updated = self.threshold_repo.upsert(
            user_id=user_id, metric=metric, value=new_val
        )
        return True, false_count, updated

    def adapt_for_alert_type(
        self, user_id: uuid.UUID | str, alert_type: str
    ) -> tuple[bool, int, UserThreshold | None]:
        """Uyarı türünü metriğe eşleyip adapt_for_metric çalıştırır."""
        metric = ALERT_TYPE_TO_METRIC.get(alert_type)
        if metric is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Geçersiz uyarı türü: {alert_type}",
            )
        return self.adapt_for_metric(user_id=user_id, metric=metric)
