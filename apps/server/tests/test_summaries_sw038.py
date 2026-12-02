"""
SW-038 Test Paketi: Günlük özet servisi (skor v1) ve /summaries uçları.
Kabul Kriteri: Sahte veriyle doğru skor.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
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
from models.alert import Alert
from models.daily_summary import DailySummary
from models.metric_sample import MetricSample
from models.session import WorkSession
from models.user import User
from services.summary_service import compute_daily_score


class TestSummariesSW038(unittest.TestCase):
    """SW-038 günlük özet skoru ve uç nokta testleri."""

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
            name="Summary User",
            email="summary@sitwise.app",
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

    def tearDown(self):
        self.db.query(DailySummary).delete()
        self.db.query(Alert).delete()
        self.db.query(MetricSample).delete()
        self.db.query(WorkSession).delete()
        self.db.query(User).delete()
        self.db.commit()
        self.db.close()

    def test_compute_daily_score_v1_formula(self):
        """Skor v1 sahte girdilerle beklenen sınır ve değerleri üretmelidir."""
        self.assertEqual(compute_daily_score(0, 0, 0, 0.0), 0)
        self.assertEqual(compute_daily_score(60, 60, 0, 16.0), 100)
        self.assertEqual(compute_daily_score(60, 30, 2, 16.0), 44)
        self.assertEqual(compute_daily_score(60, 0, 15, 4.0), 0)

    def test_daily_and_range_summaries_with_fake_data(self):
        """Sahte oturum, metrik ve uyarı verisiyle günlük skor doğru hesaplanmalı."""
        target = date(2026, 12, 2)
        base_ts = datetime(2026, 12, 2, 9, 0, 0, tzinfo=timezone.utc)
        session = WorkSession(
            user_id=self.user.id,
            device="webcam",
            started_at=base_ts,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)

        # 12 örnek: 9 tanesi 'ok' (90 sn ≈ 2 dk), 3 tanesi 'warn', avg_blink=16
        for i in range(12):
            state = "ok" if i < 9 else "warn"
            self.db.add(
                MetricSample(
                    session_id=session.id,
                    ts=base_ts + timedelta(seconds=i * 10),
                    neck_ratio=0.40 if i < 9 else 0.72,
                    shoulder_tilt=0.02,
                    distance_cm=58.0,
                    blinks_per_min=16,
                    state=state,
                )
            )
        # 2 uyarı -> -6 puan; duruş %75 -> 75 - 6 = 69
        for j in range(2):
            self.db.add(
                Alert(
                    session_id=session.id,
                    ts=base_ts + timedelta(seconds=100 + j * 10),
                    type="neck",
                    severity="warn",
                )
            )
        self.db.commit()

        res_daily = self.client.get(
            f"/api/v1/summaries/daily?date={target.isoformat()}",
            headers=self.headers,
        )
        self.assertEqual(res_daily.status_code, 200)
        body = res_daily.json()
        self.assertEqual(body["score"], 69)
        self.assertEqual(body["good_minutes"], 2)
        self.assertEqual(body["alert_count"], 2)
        self.assertAlmostEqual(body["avg_blink"], 16.0)

        # Range sorgusu kayıtlı özeti dönmeli
        res_range = self.client.get(
            f"/api/v1/summaries/range?start={target.isoformat()}"
            f"&end={target.isoformat()}",
            headers=self.headers,
        )
        self.assertEqual(res_range.status_code, 200)
        self.assertEqual(res_range.json()["total"], 1)
        self.assertEqual(res_range.json()["summaries"][0]["score"], 69)

    def test_invalid_range_and_unauthorized(self):
        """Geçersiz tarih aralığı 400, yetkisiz istek 401 dönmelidir."""
        self.assertEqual(
            self.client.get("/api/v1/summaries/daily?date=2026-12-02").status_code,
            401,
        )
        res_bad = self.client.get(
            "/api/v1/summaries/range?start=2026-12-05&end=2026-12-01",
            headers=self.headers,
        )
        self.assertEqual(res_bad.status_code, 400)
