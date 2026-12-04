"""
SW-051 Uçtan Uca Entegrasyon Test Paketi.
Tüm sunucu akışını (Auth -> Calibration -> Session -> Metrics -> Alerts ->
Feedback -> Adaptive Threshold -> Daily/Range Summary -> End Session) test eder.
Kabul Kriteri: Açık P1 hata yok.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from db.base import Base
from db.session import get_db
from main import app
import models  # noqa: F401


class TestIntegrationSW051(unittest.TestCase):
    """SW-051 uçtan uca entegrasyon testi."""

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

    def tearDown(self):
        db = self.SessionLocal()
        try:
            db.query(models.DailySummary).delete()
            db.query(models.UserThreshold).delete()
            db.query(models.AlertFeedback).delete()
            db.query(models.Alert).delete()
            db.query(models.MetricSample).delete()
            db.query(models.WorkSession).delete()
            db.query(models.CalibrationProfile).delete()
            db.query(models.User).delete()
            db.commit()
        finally:
            db.close()

    def test_full_sitwise_user_journey_e2e(self):
        """Kayıttan günlük özet ve öğrenen eşiğe kadar tüm akış hatasız çalışmalı."""
        email = "e2e-sw051@sitwise.app"
        password = "StrongPassword123!"

        # 1. Kayıt ve giriş
        res_reg = self.client.post(
            "/api/v1/auth/register",
            json={"name": "E2E User", "email": email, "password": password},
        )
        self.assertEqual(res_reg.status_code, 201)

        res_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        self.assertEqual(res_login.status_code, 200)
        token = res_login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        res_me = self.client.get("/api/v1/auth/me", headers=headers)
        self.assertEqual(res_me.status_code, 200)
        self.assertEqual(res_me.json()["email"], email)

        # 2. Kalibrasyon
        res_cal = self.client.post(
            "/api/v1/calibration/",
            json={
                "neck_mean": 0.36,
                "neck_std": 0.03,
                "shoulder_mean": 0.2,
                "shoulder_std": 0.02,
                "distance_cm": 58.0,
            },
            headers=headers,
        )
        self.assertEqual(res_cal.status_code, 201)
        self.assertEqual(
            self.client.get("/api/v1/calibration/latest", headers=headers).status_code,
            200,
        )

        # 3. Oturum başlat
        res_sess = self.client.post(
            "/api/v1/sessions/",
            json={"device": "webcam"},
            headers=headers,
        )
        self.assertEqual(res_sess.status_code, 201)
        session_id = res_sess.json()["id"]

        # 4. Metrik örnekleri gönder (bugünün UTC tarihiyle)
        now_utc = datetime.now(timezone.utc)
        today_str = now_utc.date().isoformat()
        samples = [
            {
                "ts": (now_utc + timedelta(seconds=i * 10)).isoformat(),
                "neck_ratio": 0.40 if i < 5 else 0.72,
                "shoulder_tilt": 1.0,
                "distance_cm": 56.0,
                "blinks_per_min": 16,
                "state": "ok" if i < 5 else "warn",
            }
            for i in range(6)
        ]
        res_ingest = self.client.post(
            "/api/v1/metrics/ingest",
            json={"session_id": session_id, "samples": samples},
            headers=headers,
        )
        self.assertEqual(res_ingest.status_code, 202)
        self.assertEqual(res_ingest.json()["accepted"], 6)

        # 5. 3 uyarı oluştur ve hepsini yanlış uyarı olarak işaretle
        for idx in range(3):
            res_alert = self.client.post(
                "/api/v1/alerts",
                json={
                    "session_id": session_id,
                    "ts": (now_utc + timedelta(seconds=60 + idx * 5)).isoformat(),
                    "type": "neck",
                    "severity": "warn",
                },
                headers=headers,
            )
            self.assertEqual(res_alert.status_code, 201)
            alert_id = res_alert.json()["alert_id"]

            res_fb = self.client.post(
                "/api/v1/feedback",
                json={"alert_id": alert_id, "is_false": True},
                headers=headers,
            )
            self.assertEqual(res_fb.status_code, 201)

        # 6. Öğrenen eşik tetiklenmeli (0.45 -> 0.48)
        res_adapt = self.client.post(
            "/api/v1/thresholds/adapt",
            json={"alert_type": "neck"},
            headers=headers,
        )
        self.assertEqual(res_adapt.status_code, 200)
        self.assertTrue(res_adapt.json()["adapted"])
        self.assertEqual(res_adapt.json()["false_alert_count"], 3)
        self.assertAlmostEqual(res_adapt.json()["threshold"]["value"], 0.48)

        # 7. Günlük özet ve tarih aralığı özeti
        res_daily = self.client.get(
            f"/api/v1/summaries/daily?date={today_str}",
            headers=headers,
        )
        self.assertEqual(res_daily.status_code, 200)
        daily_body = res_daily.json()
        # 5/6 ok ≈ 83.33 - (3 * 3) = 74
        self.assertEqual(daily_body["score"], 74)
        self.assertEqual(daily_body["alert_count"], 3)

        res_range = self.client.get(
            f"/api/v1/summaries/range?start={today_str}&end={today_str}",
            headers=headers,
        )
        self.assertEqual(res_range.status_code, 200)
        self.assertEqual(res_range.json()["total"], 1)

        # 8. Oturumu kapat ve çıkış yap
        res_end = self.client.patch(
            f"/api/v1/sessions/{session_id}/end", headers=headers
        )
        self.assertEqual(res_end.status_code, 200)
        self.assertIsNotNone(res_end.json()["ended_at"])

        res_logout = self.client.post("/api/v1/auth/logout", headers=headers)
        self.assertEqual(res_logout.status_code, 204)
