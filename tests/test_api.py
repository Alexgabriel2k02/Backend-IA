import unittest

from src.Infrastructure.Model import Campaign, Conversion, Metric, Publication, User
from src.config.data_base import db
from src.routes import create_app


class NexoraApiTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "JWT_SECRET_KEY": "test-secret",
        })
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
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

    def test_protected_routes_require_token(self):
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()