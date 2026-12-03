"""
SW-046 Test Paketi: Öğrenen eşik (/thresholds ve adaptasyon).
Kabul Kriteri: 3 yanlış uyarıdan sonra eşik değişiyor; testi var.
"""

from __future__ import annotations

from datetime import datetime, timezone
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core.security import create_access_token, hash_password
from db.base import Base
from db.session import get_db
from main import app
import models  # noqa: F401
from models.alert import Alert, AlertFeedback
from models.session import WorkSession
from models.threshold import UserThreshold
from models.user import User


class TestThresholdsSW046(unittest.TestCase):
    """SW-046 öğrenen eşik ve /thresholds uç noktaları testleri."""

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(cls.engine)
        cls.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=cls.engine,
        )

        def override_get_db():
            db = cls.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        Base.metadata.drop_all(cls.engine)

    def setUp(self):
        self.db = self.SessionLocal()
        self.user = User(
            name="Threshold User",
            email="threshold@sitwise.app",
            password_hash=hash_password("Password123!"),
            is_active=True,
        )
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)
        self.token = create_access_token(
            {"sub": str(self.user.id), "email": self.user.email}
        )
        self.headers = {"Authorization": f"Bearer {self.token}"}

        self.session = WorkSession(
            user_id=self.user.id,
            device="webcam",
            started_at=datetime.now(timezone.utc),
        )
        self.db.add(self.session)
        self.db.commit()
        self.db.refresh(self.session)

    def tearDown(self):
        self.db.query(UserThreshold).delete()
        self.db.query(AlertFeedback).delete()
        self.db.query(Alert).delete()
        self.db.query(WorkSession).delete()
        self.db.query(User).delete()
        self.db.commit()
        self.db.close()

    def _add_false_alert(self, alert_type: str, is_false: bool = True) -> None:
        alert = Alert(
            session_id=self.session.id,
            ts=datetime.now(timezone.utc),
            type=alert_type,
            severity="warn",
        )
        self.db.add(alert)
        self.db.commit()
        self.db.refresh(alert)

        fb = AlertFeedback(alert_id=alert.id, is_false=is_false)
        self.db.add(fb)
        self.db.commit()

    def test_threshold_shifts_after_three_false_alerts(self):
        """2 yanlış uyarıda eşik değişmemeli; 3. yanlış uyarıdan sonra kaymalıdır."""
        # 1. ve 2. yanlış uyarı -> değişiklik yok
        self._add_false_alert("neck", is_false=True)
        self._add_false_alert("neck", is_false=True)
        # Doğru uyarı (is_false=False) sayılmamalı
        self._add_false_alert("neck", is_false=False)

        res_before = self.client.post(
            "/api/v1/thresholds/adapt",
            json={"metric": "neck_ratio"},
            headers=self.headers,
        )
        self.assertEqual(res_before.status_code, 200)
        self.assertFalse(res_before.json()["adapted"])
        self.assertEqual(res_before.json()["false_alert_count"], 2)
        self.assertIsNone(res_before.json()["threshold"])

        # 3. yanlış uyarı -> eşik 0.45'ten 0.48'e kaymalı
        self._add_false_alert("neck", is_false=True)
        res_after = self.client.post(
            "/api/v1/thresholds/adapt",
            json={"alert_type": "neck"},
            headers=self.headers,
        )
        self.assertEqual(res_after.status_code, 200)
        body = res_after.json()
        self.assertTrue(body["adapted"])
        self.assertEqual(body["false_alert_count"], 3)
        self.assertIsNotNone(body["threshold"])
        self.assertAlmostEqual(body["threshold"]["value"], 0.48)

        # DB'de kayıtlı olmalı
        row = (
            self.db.query(UserThreshold)
            .filter(
                UserThreshold.user_id == self.user.id,
                UserThreshold.metric == "neck_ratio",
            )
            .first()
        )
        self.assertIsNotNone(row)
        self.assertAlmostEqual(row.value, 0.48)

    def test_thresholds_crud_and_unauthorized(self):
        """GET, PUT, DELETE /thresholds ve yetkisiz 401 testi."""
        self.assertEqual(self.client.get("/api/v1/thresholds/").status_code, 401)

        res_put = self.client.put(
            "/api/v1/thresholds/",
            json={"metric": "distance_cm", "value": 42.0},
            headers=self.headers,
        )
        self.assertEqual(res_put.status_code, 200)
        self.assertAlmostEqual(res_put.json()["value"], 42.0)

        res_list = self.client.get("/api/v1/thresholds/", headers=self.headers)
        self.assertEqual(res_list.status_code, 200)
        self.assertEqual(len(res_list.json()["thresholds"]), 1)

        res_del = self.client.delete(
            "/api/v1/thresholds/distance_cm", headers=self.headers
        )
        self.assertEqual(res_del.status_code, 204)
