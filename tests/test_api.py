import json
import unittest
from io import BytesIO
from unittest.mock import patch

from sqlalchemy import inspect, text

from src.Application.Service.demo_data_service import create_demo_dataset
from src.Infrastructure.Model import Campaign, Conversion, Metric, Publication, User
from src.config.data_base import db
from src.routes import create_app


class NexoraApiTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "JWT_SECRET_KEY": "test-secret",
            "GEMINI_API_KEY": "test-gemini-api-key",
            "GEMINI_MODEL": "gemini-test",
            "SEED_SAMPLE_DATA_ON_REGISTER": False,
        })
        self.context = self.app.app_context()
        self.context.push()
        self.assertEqual(db.engine.dialect.name, "sqlite")
        self.assertTrue({
            "usuarios", "campanhas", "publicacoes", "metricas", "conversoes"
        }.issubset(inspect(db.engine).get_table_names()))
        self.assertEqual(db.session.execute(text("PRAGMA foreign_keys")).scalar_one(), 1)
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_campaign_metrics_and_analytics_flow(self):
        response = self.client.post("/api/auth/register", json={
            "name": "Analista de teste",
            "email": "analista@example.test",
            "password": "senha-segura-123",
        })
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.get_json())
        self.assertNotIn("password_hash", response.get_json())

        response = self.client.post("/api/auth/login", json={
            "email": "analista@example.test",
            "password": "senha-segura-123",
        })
        self.assertEqual(response.status_code, 200)
        headers = {"Authorization": f"Bearer {response.get_json()['access_token']}"}

        response = self.client.post("/api/campaigns", headers=headers, json={
            "name": "Campanha teste",
            "start_date": "2026-01-01",
            "end_date": "2026-01-31",
        })
        self.assertEqual(response.status_code, 201)
        campaign_id = response.get_json()["id"]
        current_user = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(current_user.status_code, 200)
        self.assertEqual(current_user.get_json()["email"], "analista@example.test")
        self.assertEqual(len(self.client.get("/api/campaigns", headers=headers).get_json()), 1)

        response = self.client.post(
            f"/api/campaigns/{campaign_id}/publications",
            headers=headers,
            json={
                "title": "Dicas para poupar",
                "theme": "planejamento financeiro",
                "format": "reels",
                "published_at": "2026-01-10T12:00:00",
            },
        )
        self.assertEqual(response.status_code, 201)
        publication_id = response.get_json()["id"]

        self.client.put(
            f"/api/publications/{publication_id}/metrics",
            headers=headers,
            json={"views": 1000, "clicks": 100, "likes": 80},
        )
        self.client.put(
            f"/api/publications/{publication_id}/conversions",
            headers=headers,
            json={"downloads": 50, "signups": 20, "active_users": 10},
        )

        dashboard = self.client.get("/api/dashboard", headers=headers).get_json()
        self.assertEqual(dashboard["totals"]["views"], 1000)
        self.assertEqual(dashboard["totals"]["active_users"], 10)

        funnel = self.client.get("/api/analysis/conversion", headers=headers).get_json()
        self.assertEqual(funnel["stages"][1]["conversion_from_previous"], 0.1)
        self.assertEqual(funnel["stages"][2]["conversion_from_previous"], 0.5)

        filtered = self.client.get(
            "/api/publications?format=reels&theme=planejamento",
            headers=headers,
        ).get_json()
        self.assertEqual(len(filtered), 1)

        comparison = self.client.get(
            "/api/analysis/breakdown?by=format", headers=headers
        ).get_json()
        self.assertEqual(comparison[0]["download_rate"], 0.05)

        self.assertEqual(self.client.get("/api/recommendations", headers=headers).status_code, 200)
        report = self.client.get("/api/reports/publications.csv", headers=headers)
        self.assertEqual(report.status_code, 200)
        self.assertIn("text/csv", report.content_type)

        provider_response = BytesIO(json.dumps({
            "candidates": [{
                "content": {"parts": [{"text": "Você teve 1.000 visualizações."}]}
            }]
        }).encode("utf-8"))
        with patch(
            "src.Application.Service.assistant_service.urlopen",
            return_value=provider_response,
        ) as gemini_request:
            assistant = self.client.post(
                "/api/assistant/chat",
                headers=headers,
                json={"message": "Explique meus resultados"},
            )
        self.assertEqual(assistant.status_code, 200)
        self.assertEqual(assistant.get_json(), {"answer": "Você teve 1.000 visualizações."})
        outbound_request = gemini_request.call_args.args[0]
        self.assertEqual(outbound_request.get_header("X-goog-api-key"), "test-gemini-api-key")
        request_payload = json.loads(outbound_request.data.decode("utf-8"))
        assistant_input = json.loads(
            request_payload["contents"][0]["parts"][0]["text"]
        )
        self.assertEqual(
            assistant_input["analytics"]["dashboard"]["totals"]["views"], 1000
        )
        self.assertNotIn(
            "Dicas para poupar",
            json.dumps(assistant_input["analytics"], ensure_ascii=False),
        )

        publications = self.client.get(
            f"/api/campaigns/{campaign_id}/publications", headers=headers
        )
        self.assertEqual(len(publications.get_json()), 1)

        updated_publication = self.client.put(
            f"/api/publications/{publication_id}",
            headers=headers,
            json={"title": "Título atualizado"},
        )
        self.assertEqual(updated_publication.status_code, 200)
        updated_campaign = self.client.put(
            f"/api/campaigns/{campaign_id}",
            headers=headers,
            json={"name": "Campanha atualizada"},
        )
        self.assertEqual(updated_campaign.status_code, 200)
        deleted_campaign = self.client.delete(
            f"/api/campaigns/{campaign_id}", headers=headers
        )
        self.assertEqual(deleted_campaign.status_code, 200)

    def test_protected_routes_require_token(self):
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 401)
        assistant = self.client.post("/api/assistant/chat", json={"message": "Oi"})
        self.assertEqual(assistant.status_code, 401)

    def test_cors_accepts_configured_lan_and_public_origins(self):
        app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "JWT_SECRET_KEY": "test-secret",
            "CORS_ORIGINS": (
                "http://localhost:5173, http://192.168.1.25:5173,"
                " https://demo.example.com"
            ),
        })
        try:
            response = app.test_client().options(
                "/api/auth/login",
                headers={
                    "Origin": "http://192.168.1.25:5173",
                    "Access-Control-Request-Method": "POST",
                },
            )
            self.assertEqual(
                response.headers.get("Access-Control-Allow-Origin"),
                "http://192.168.1.25:5173",
            )
        finally:
            with app.app_context():
                db.session.remove()
                db.drop_all()
                db.engine.dispose()

    def test_password_hashes_use_compatible_scheme_and_legacy_errors_are_safe(self):
        user = User(name="Teste", email="password@example.test")
        user.set_password("senha-segura-123")
        self.assertTrue(user.password_hash.startswith("pbkdf2:sha256"))
        self.assertTrue(user.check_password("senha-segura-123"))
        self.assertFalse(user.check_password("senha-incorreta"))

        legacy_user = User(
            name="Legado",
            email="legacy@example.test",
            password_hash="scrypt:32768:8:1$salt$" + ("0" * 128),
        )
        self.assertFalse(legacy_user.check_password("senha-segura-123"))

    def test_registration_persists_private_demo_dataset_for_each_new_user(self):
        self.app.config["SEED_SAMPLE_DATA_ON_REGISTER"] = True
        first = self.client.post("/api/auth/register", json={
            "name": "Pessoa Um",
            "email": "pessoa.um@example.test",
            "password": "senha-segura-123",
        })
        second = self.client.post("/api/auth/register", json={
            "name": "Pessoa Dois",
            "email": "pessoa.dois@example.test",
            "password": "senha-segura-456",
        })
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)

        first_id = first.get_json()["id"]
        second_id = second.get_json()["id"]
        self.assertEqual(
            Campaign.query.filter_by(created_by=first_id, is_simulated=True).count(),
            6,
        )
        self.assertEqual(
            Campaign.query.filter_by(created_by=second_id, is_simulated=True).count(),
            6,
        )
        self.assertEqual(
            Publication.query.join(Campaign).filter(
                Campaign.created_by == first_id
            ).count(),
            120,
        )
        self.assertEqual(
            Publication.query.join(Campaign).filter(
                Campaign.created_by == second_id
            ).count(),
            120,
        )
        self.assertFalse(create_demo_dataset(first_id))
        self.assertEqual(
            Campaign.query.filter(
                Campaign.created_by.notin_([first_id, second_id])
            ).count(),
            0,
        )

    def test_assistant_validates_message_and_reports_missing_configuration(self):
        registration = self.client.post("/api/auth/register", json={
            "name": "Analista de teste",
            "email": "assistant@example.test",
            "password": "senha-segura-123",
        })
        self.assertEqual(registration.status_code, 201)
        login = self.client.post("/api/auth/login", json={
            "email": "assistant@example.test",
            "password": "senha-segura-123",
        })
        headers = {
            "Authorization": "Bearer " + login.get_json()["access_token"]
        }

        for payload in ({}, {"message": " "}, {"message": "x" * 2001}):
            response = self.client.post(
                "/api/assistant/chat", headers=headers, json=payload
            )
            self.assertEqual(response.status_code, 400)

        self.app.config["GEMINI_API_KEY"] = ""
        response = self.client.post(
            "/api/assistant/chat",
            headers=headers,
            json={"message": "Como estão meus resultados?"},
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"], "assistant_not_configured")


if __name__ == "__main__":
    unittest.main()