"""
SW-037 Uç Noktaları Test Paketi: /alerts ve /feedback
Kabul Kriteri: Uyarı ve geri bildirim DB'de; hatalı JSON 422; yetkisiz 401;
bilinmeyen session_id/alert_id 404.
"""

from __future__ import annotations

from datetime import datetime, timezone
import unittest
import uuid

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
from models.user import User


class TestEndpointsSW037(unittest.TestCase):
    """SW-037 /alerts ve /feedback uç noktaları testleri."""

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
            name="Test User",
            email="alerts-user@sitwise.app",
            password_hash=hash_password("Password123!"),
            is_active=True,
        )
        self.other_user = User(
            name="Other User",
            email="other-user@sitwise.app",
            password_hash=hash_password("Password123!"),
            is_active=True,
        )
        self.db.add_all([self.user, self.other_user])
        self.db.commit()
        self.db.refresh(self.user)
        self.db.refresh(self.other_user)

        self.token = create_access_token(
            {"sub": str(self.user.id), "email": self.user.email}
        )
        self.headers = {"Authorization": f"Bearer {self.token}"}

        self.other_token = create_access_token(
            {"sub": str(self.other_user.id), "email": self.other_user.email}
        )
        self.other_headers = {"Authorization": f"Bearer {self.other_token}"}

    def tearDown(self):
        self.db.query(AlertFeedback).delete()
        self.db.query(Alert).delete()
        self.db.query(models.WorkSession).delete()
        self.db.query(models.User).delete()
        self.db.commit()
        self.db.close()

    def _create_session(self, headers: dict[str, str] | None = None) -> str:
        res = self.client.post(
            "/api/v1/sessions/",
            json={"device": "webcam"},
            headers=headers or self.headers,
        )
        self.assertEqual(res.status_code, 201)
        return res.json()["id"]

    # -----------------------------------------------------------------------
    # Başarılı Akış Testleri (DB kalıcılığı dahil)
    # -----------------------------------------------------------------------

    def test_alerts_and_feedback_flow_persisted_in_db(self):
        """POST /alerts ve POST /feedback kayıtları veritabanına yazılmalıdır."""
        session_id = self._create_session()
        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. POST /api/v1/alerts ile uyarı oluştur
        res_create = self.client.post(
            "/api/v1/alerts",
            json={
                "session_id": session_id,
                "ts": now_iso,
                "type": "neck",
                "severity": "warn",
            },
            headers=self.headers,
        )
        self.assertEqual(res_create.status_code, 201)
        alert_data = res_create.json()
        alert_id = alert_data["alert_id"]
        self.assertEqual(alert_data["id"], alert_id)
        self.assertEqual(alert_data["session_id"], session_id)
        self.assertEqual(alert_data["type"], "neck")
        self.assertEqual(alert_data["severity"], "warn")

        # DB doğrulaması: Alert satırı gerçekten DB'de olmalı
        db_alert = self.db.query(Alert).filter(Alert.id == uuid.UUID(alert_id)).first()
        self.assertIsNotNone(db_alert)
        self.assertEqual(db_alert.type, "neck")

        # 2. GET /api/v1/alerts/ ile listele (hem filtresiz hem session_id filtreli)
        res_list = self.client.get("/api/v1/alerts/", headers=self.headers)
        self.assertEqual(res_list.status_code, 200)
        self.assertEqual(res_list.json()["total"], 1)
        self.assertEqual(res_list.json()["alerts"][0]["id"], alert_id)

        res_filtered = self.client.get(
            f"/api/v1/alerts/?session_id={session_id}", headers=self.headers
        )
        self.assertEqual(res_filtered.status_code, 200)
        self.assertEqual(res_filtered.json()["total"], 1)

        # 3. GET /api/v1/alerts/{alert_id} ile tek uyarı detayı
        res_get = self.client.get(f"/api/v1/alerts/{alert_id}", headers=self.headers)
        self.assertEqual(res_get.status_code, 200)
        self.assertEqual(res_get.json()["id"], alert_id)

        # 4. POST /api/v1/feedback ile sözleşme uyumlu geri bildirim gönder
        res_fb = self.client.post(
            "/api/v1/feedback",
            json={"alert_id": alert_id, "is_false": True},
            headers=self.headers,
        )
        self.assertEqual(res_fb.status_code, 201)
        fb_data = res_fb.json()
        self.assertEqual(fb_data["alert_id"], alert_id)
        self.assertTrue(fb_data["is_false"])

        # DB doğrulaması: AlertFeedback satırı gerçekten DB'de olmalı
        db_fb = (
            self.db.query(AlertFeedback)
            .filter(AlertFeedback.alert_id == uuid.UUID(alert_id))
            .first()
        )
        self.assertIsNotNone(db_fb)
        self.assertTrue(db_fb.is_false)

        # 5. POST /api/v1/alerts/{alert_id}/feedback ile güncelleme (idempotent)
        res_fb_nested = self.client.post(
            f"/api/v1/alerts/{alert_id}/feedback",
            json={"is_false": False},
            headers=self.headers,
        )
        self.assertEqual(res_fb_nested.status_code, 201)
        self.assertFalse(res_fb_nested.json()["is_false"])
        self.db.expire_all()
        db_fb_updated = (
            self.db.query(AlertFeedback)
            .filter(AlertFeedback.alert_id == uuid.UUID(alert_id))
            .first()
        )
        self.assertFalse(db_fb_updated.is_false)

    # -----------------------------------------------------------------------
    # 404 ve Sahiplik İzolasyonu Testleri
    # -----------------------------------------------------------------------

    def test_unknown_ids_and_cross_user_access_return_404(self):
        """Bilinmeyen session_id/alert_id ve başka kullanıcı erişimi 404 dönmeli."""
        unknown_id = str(uuid.uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()

        # Bilinmeyen session_id ile uyarı oluşturma -> 404
        res_bad_sess = self.client.post(
            "/api/v1/alerts/",
            json={
                "session_id": unknown_id,
                "ts": now_iso,
                "type": "blink",
                "severity": "info",
            },
            headers=self.headers,
        )
        self.assertEqual(res_bad_sess.status_code, 404)

        # Bilinmeyen alert_id ile detay ve feedback -> 404
        res_unknown_alert = self.client.get(
            f"/api/v1/alerts/{unknown_id}", headers=self.headers
        )
        self.assertEqual(res_unknown_alert.status_code, 404)
        self.assertEqual(
            self.client.post(
                "/api/v1/feedback",
                json={"alert_id": unknown_id, "is_false": True},
                headers=self.headers,
            ).status_code,
            404,
        )

        # Başka kullanıcının oturumuna uyarı ve uyarısına feedback -> 404
        session_id = self._create_session()
        res_alert = self.client.post(
            "/api/v1/alerts/",
            json={
                "session_id": session_id,
                "ts": now_iso,
                "type": "distance",
                "severity": "warn",
            },
            headers=self.headers,
        )
        alert_id = res_alert.json()["id"]

        self.assertEqual(
            self.client.post(
                "/api/v1/alerts/",
                json={
                    "session_id": session_id,
                    "ts": now_iso,
                    "type": "shoulder",
                    "severity": "info",
                },
                headers=self.other_headers,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/feedback",
                json={"alert_id": alert_id, "is_false": True},
                headers=self.other_headers,
            ).status_code,
            404,
        )

    # -----------------------------------------------------------------------
    # 422 ve 401 Doğrulama Testleri
    # -----------------------------------------------------------------------

    def test_invalid_payloads_return_422(self):
        """Hatalı JSON gövdeleri 422 dönmelidir."""
        now_iso = datetime.now(timezone.utc).isoformat()

        # Geçersiz type
        res_bad_type = self.client.post(
            "/api/v1/alerts",
            json={
                "session_id": "some-id",
                "ts": now_iso,
                "type": "invalid_type",
                "severity": "warn",
            },
            headers=self.headers,
        )
        self.assertEqual(res_bad_type.status_code, 422)

        # Geçersiz severity
        res_bad_sev = self.client.post(
            "/api/v1/alerts",
            json={
                "session_id": "some-id",
                "ts": now_iso,
                "type": "neck",
                "severity": "critical",
            },
            headers=self.headers,
        )
        self.assertEqual(res_bad_sev.status_code, 422)

        # Eksik alert_id veya is_false (/feedback)
        self.assertEqual(
            self.client.post(
                "/api/v1/feedback",
                json={"is_false": True},
                headers=self.headers,
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/feedback",
                json={"alert_id": ""},
                headers=self.headers,
            ).status_code,
            422,
        )

    def test_unauthorized_requests_return_401(self):
        """Token olmadan istekler 401 dönmelidir."""
        self.assertEqual(self.client.get("/api/v1/alerts/").status_code, 401)
        self.assertEqual(self.client.post("/api/v1/alerts", json={}).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/feedback", json={}).status_code, 401)
        self.assertEqual(
            self.client.post("/api/v1/alerts/abc/feedback", json={}).status_code, 401
        )
