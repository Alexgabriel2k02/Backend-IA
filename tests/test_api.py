import json
import unittest
from datetime import datetime
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch

from sqlalchemy import inspect, text

from src.Application.Service.demo_data_service import (
    LEGACY_DEMO_CAPTION,
    create_demo_dataset,
    seed_demo_performance,
    upgrade_legacy_demo_captions,
)
from src.Infrastructure.Model import (
    Campaign,
    CaptionExperiment,
    Conversion,
    Metric,
    Publication,
    User,
)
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
            "SERPAPI_API_KEY": "test-serpapi-api-key",
            "SEED_SAMPLE_DATA_ON_REGISTER": False,
        })
        self.context = self.app.app_context()
        self.context.push()
        self.assertEqual(db.engine.dialect.name, "sqlite")
        self.assertTrue({
            "usuarios", "campanhas", "publicacoes", "metricas", "conversoes",
            "caption_experiments", "caption_variants",
        }.issubset(inspect(db.engine).get_table_names()))
        self.assertIn(
            "instagram_media_id",
            {column["name"] for column in inspect(db.engine).get_columns("publicacoes")},
        )
        self.assertIn(
            "reach",
            {column["name"] for column in inspect(db.engine).get_columns("metricas")},
        )
        self.assertIn(
            "reach_available",
            {column["name"] for column in inspect(db.engine).get_columns("metricas")},
        )
        self.assertIn(
            "results_recorded",
            {
                column["name"]
                for column in inspect(db.engine).get_columns("caption_experiments")
            },
        )
        self.assertIn(
            "reach_available",
            {column["name"] for column in inspect(db.engine).get_columns("metricas")},
        )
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
        self.assertFalse(response.get_json()["is_simulated"])
        simulated_campaign = self.client.post(
            "/api/campaigns",
            headers=headers,
            json={"name": "Dados de demonstração", "is_simulated": True},
        )
        self.assertEqual(simulated_campaign.status_code, 201)
        self.assertTrue(simulated_campaign.get_json()["is_simulated"])
        simulated_publication = self.client.post(
            f"/api/campaigns/{simulated_campaign.get_json()['id']}/publications",
            headers=headers,
            json={
                "title": "Publicação demonstrativa",
                "theme": "poupança",
                "format": "carousel",
                "published_at": "2026-01-15T12:00:00",
            },
        )
        self.assertEqual(simulated_publication.status_code, 201)
        self.assertTrue(simulated_publication.get_json()["is_simulated"])
        self.assertEqual(simulated_publication.get_json()["data_source"], "simulated")
        invalid_simulation_flag = self.client.post(
            "/api/campaigns",
            headers=headers,
            json={"name": "Flag inválida", "is_simulated": "true"},
        )
        self.assertEqual(invalid_simulation_flag.status_code, 400)
        current_user = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(current_user.status_code, 200)
        self.assertEqual(current_user.get_json()["email"], "analista@example.test")
        self.assertEqual(len(self.client.get("/api/campaigns", headers=headers).get_json()), 2)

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
        self.assertEqual(response.get_json()["data_source"], "unmeasured")
        publication_id = response.get_json()["id"]

        self.client.put(
            f"/api/publications/{publication_id}/metrics",
            headers=headers,
            json={"views": 1000, "clicks": 100, "likes": 80},
        )
        invalid_counts = self.client.put(
            f"/api/publications/{publication_id}/metrics",
            headers=headers,
            json={"views": -1},
        )
        self.assertEqual(invalid_counts.status_code, 400)
        invalid_boolean_count = self.client.put(
            f"/api/publications/{publication_id}/metrics",
            headers=headers,
            json={"reach": True},
        )
        self.assertEqual(invalid_boolean_count.status_code, 400)
        self.client.put(
            f"/api/publications/{publication_id}/conversions",
            headers=headers,
            json={"downloads": 50, "signups": 20, "active_users": 10},
        )

        dashboard = self.client.get("/api/dashboard", headers=headers).get_json()
        self.assertEqual(dashboard["totals"]["views"], 1000)
        self.assertEqual(dashboard["totals"]["active_users"], 10)
        self.assertEqual(dashboard["data_sources"]["simulated_publications"], 1)
        self.assertEqual(dashboard["data_sources"]["recorded_publications"], 1)
        self.assertEqual(dashboard["data_sources"]["unmeasured_publications"], 0)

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
        comparison_by_format = {
            item["format"]: item for item in comparison
        }
        self.assertEqual(comparison_by_format["reels"]["download_rate"], 0.05)
        self.assertIsNone(comparison_by_format["carousel"]["download_rate"])
        self.assertEqual(
            comparison_by_format["reels"]["click_to_download_rate"], 0.5
        )

        reach_zero_response = self.client.put(
            f"/api/publications/{publication_id}/metrics",
            headers=headers,
            json={"reach": 0},
        )
        self.assertEqual(reach_zero_response.status_code, 200)
        publication_row = next(
            row for row in self.client.get(
                "/api/publications", headers=headers
            ).get_json()
            if row["publication_id"] == publication_id
        )
        self.assertTrue(publication_row["reach_available"])
        self.assertEqual(publication_row["exposures"], 0)
        zero_exposure_funnel = self.client.get(
            "/api/analysis/conversion", headers=headers
        ).get_json()
        self.assertEqual(zero_exposure_funnel["stages"][0]["count"], 0)
        self.assertIsNone(
            zero_exposure_funnel["stages"][1]["conversion_from_previous"]
        )

        recommendations = self.client.get(
            "/api/recommendations", headers=headers
        ).get_json()
        self.assertEqual(recommendations["status"], "insufficient_data")
        self.assertEqual(recommendations["source"], "recorded_data_only")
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
        self.assertIn("content_patterns", assistant_input["analytics"])
        self.assertNotIn(
            "Dicas para poupar",
            json.dumps(assistant_input["analytics"], ensure_ascii=False),
        )
        self.assertNotIn(
            "Descubra dicas para organizar seu orçamento",
            json.dumps(assistant_input["analytics"], ensure_ascii=False),
        )

        publications  = self.client.get(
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
        self.assertEqual(
            self.client.get("/api/analysis/content").status_code, 401
        )
        self.assertEqual(
            self.client.get("/api/analysis/topic-trends").status_code, 401
        )
        self.assertEqual(
            self.client.get("/api/content/experiments").status_code, 401
        )
        self.assertEqual(
            self.client.post("/api/content/variations", json={}).status_code, 401
        )

    def test_cors_accepts_configured_lan_and_public_origins(self):
        app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "JWT_SECRET_KEY": "test-secret",
            "CORS_ORIGINS": (
                "http://localhost:5173, http://192.168.1.3:5173,"
                " http://192.168.1.6:5173,"
                " https://demo.example.com"
            ),
        })
        try:
            client = app.test_client()
            origin = "http://192.168.1.6:5173"
            response = client.options(
                "/api/auth/register",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.headers.get("Access-Control-Allow-Origin"),
                origin,
            )
            self.assertIn("POST", response.headers["Access-Control-Allow-Methods"])
            self.assertIn("content-type", response.headers["Access-Control-Allow-Headers"].lower())

            users_before = User.query.count()
            invalid_registration = client.post(
                "/api/auth/register",
                headers={"Origin": origin},
                json={"name": "", "email": "invalid@example.test", "password": "senha-123"},
            )
            self.assertEqual(invalid_registration.status_code, 400)
            self.assertEqual(
                invalid_registration.headers.get("Access-Control-Allow-Origin"), origin
            )
            self.assertEqual(User.query.count(), users_before)

            protected_preflight = client.options(
                "/api/auth/me",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "authorization",
                },
            )
            self.assertEqual(
                protected_preflight.headers.get("Access-Control-Allow-Origin"), origin
            )
            self.assertIn("authorization", protected_preflight.headers[
                "Access-Control-Allow-Headers"
            ].lower())

            unauthorized = client.options(
                "/api/auth/register",
                headers={
                    "Origin": "http://192.168.1.99:5173",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            self.assertNotIn("Access-Control-Allow-Origin", unauthorized.headers)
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
        self.assertGreater(
            Publication.query.join(Campaign).filter(
                Campaign.created_by == first_id
            ).with_entities(Publication.caption).distinct().count(),
            1,
        )
        self.assertEqual(
            Publication.query.join(Campaign).filter(
                Campaign.created_by == second_id
            ).count(),
            120,
        )
        self.assertFalse(create_demo_dataset(first_id))
        self.assertEqual(
            Metric.query.join(Publication).join(Campaign)
            .filter(Campaign.created_by == first_id).count(),
            120,
        )
        self.assertEqual(
            Conversion.query.join(Publication).join(Campaign)
            .filter(Campaign.created_by == first_id).count(),
            120,
        )
        self.assertEqual(
            Campaign.query.filter_by(created_by=first_id, is_simulated=True)
            .join(Publication)
            .join(Metric)
            .count(),
            120,
        )
        self.assertEqual(
            Campaign.query.filter(
                Campaign.created_by.notin_([first_id, second_id])
            ).count(),
            0,
        )

    def test_demo_metrics_are_deterministic_labeled_and_backfilled_idempotently(self):
        user = User(
            name="Demonstração de métricas",
            email="demo-metrics@example.test",
            password_hash="test-hash",
        )
        db.session.add(user)
        db.session.flush()
        demo_campaign = Campaign(
            name="Campanha demonstrativa",
            is_simulated=True,
            created_by=user.id,
        )
        real_campaign = Campaign(
            name="Campanha real",
            is_simulated=False,
            created_by=user.id,
        )
        db.session.add_all([demo_campaign, real_campaign])
        db.session.flush()
        demo_publication = Publication(
            campaign=demo_campaign,
            title="Publicação demonstrativa",
            theme="economia",
            format="reels",
            published_at=datetime(2026, 3, 1, 10),
        )
        real_publication = Publication(
            campaign=real_campaign,
            title="Publicação sem métricas",
            theme="economia",
            format="reels",
            published_at=datetime(2026, 3, 1, 10),
        )
        db.session.add_all([demo_publication, real_publication])
        db.session.commit()

        self.assertEqual(seed_demo_performance(), 2)
        db.session.commit()
        generated_metric = demo_publication.metric.to_dict()
        generated_conversion = demo_publication.conversion.to_dict()
        self.assertGreater(generated_metric["reach"], 0)
        self.assertTrue(generated_metric["reach_available"])
        self.assertGreater(generated_metric["clicks"], 0)
        self.assertLessEqual(generated_conversion["active_users"], generated_conversion["signups"])
        self.assertLessEqual(generated_conversion["signups"], generated_conversion["downloads"])
        self.assertEqual(seed_demo_performance(), 0)
        self.assertEqual(demo_publication.metric.to_dict(), generated_metric)
        self.assertEqual(demo_publication.conversion.to_dict(), generated_conversion)
        self.assertIsNone(real_publication.metric)
        self.assertIsNone(real_publication.conversion)
        self.assertEqual(demo_publication.to_dict()["data_source"], "simulated")

    def test_legacy_caption_upgrade_is_idempotent_and_only_updates_demo_posts(self):
        user = User(
            name="Demonstração",
            email="caption-upgrade@example.test",
            password_hash="test-hash",
        )
        db.session.add(user)
        db.session.flush()
        demo_campaign = Campaign(
            name="Campanha simulada antiga",
            is_simulated=True,
            created_by=user.id,
        )
        user_campaign = Campaign(
            name="Campanha própria",
            is_simulated=False,
            created_by=user.id,
        )
        db.session.add_all([demo_campaign, user_campaign])
        db.session.flush()
        demo_publication = Publication(
            campaign=demo_campaign,
            title="Post demonstrativo",
            theme="economia",
            format="reels",
            caption=LEGACY_DEMO_CAPTION,
            published_at=datetime(2026, 3, 1, 10),
        )
        user_publication = Publication(
            campaign=user_campaign,
            title="Post próprio",
            theme="economia",
            format="reels",
            caption=LEGACY_DEMO_CAPTION,
            published_at=datetime(2026, 3, 1, 10),
        )
        db.session.add_all([demo_publication, user_publication])
        db.session.commit()

        self.assertEqual(upgrade_legacy_demo_captions(), 1)
        updated_caption = demo_publication.caption
        self.assertNotEqual(updated_caption, LEGACY_DEMO_CAPTION)
        self.assertEqual(upgrade_legacy_demo_captions(), 0)
        self.assertEqual(demo_publication.caption, updated_caption)
        self.assertEqual(user_publication.caption, LEGACY_DEMO_CAPTION)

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

    def test_content_lab_uses_account_scoped_data_and_measured_experiments(self):
        registration = self.client.post("/api/auth/register", json={
            "name": "Analista laboratório",
            "email": "lab@example.test",
            "password": "senha-segura-123",
        })
        other_registration = self.client.post("/api/auth/register", json={
            "name": "Outra pessoa",
            "email": "other-lab@example.test",
            "password": "senha-segura-456",
        })
        self.assertEqual(registration.status_code, 201)
        self.assertEqual(other_registration.status_code, 201)
        login = self.client.post("/api/auth/login", json={
            "email": "lab@example.test",
            "password": "senha-segura-123",
        })
        other_login = self.client.post("/api/auth/login", json={
            "email": "other-lab@example.test",
            "password": "senha-segura-456",
        })
        headers = {"Authorization": "Bearer " + login.get_json()["access_token"]}
        other_headers = {
            "Authorization": "Bearer " + other_login.get_json()["access_token"]
        }

        campaign_response = self.client.post(
            "/api/campaigns",
            headers=headers,
            json={"name": "Campanha de teste"},
        )
        campaign_id = campaign_response.get_json()["id"]
        publication_response = self.client.post(
            f"/api/campaigns/{campaign_id}/publications",
            headers=headers,
            json={
                "title": "Planejamento para começar",
                "theme": "planejamento financeiro",
                "format": "reels",
                "published_at": "2026-03-01T10:00:00",
            },
        )
        publication_id = publication_response.get_json()["id"]
        self.client.put(
            f"/api/publications/{publication_id}/metrics",
            headers=headers,
            json={"views": 1000, "clicks": 100},
        )
        self.client.put(
            f"/api/publications/{publication_id}/conversions",
            headers=headers,
            json={"downloads": 50, "signups": 20, "active_users": 10},
        )

        content = self.client.get("/api/analysis/content", headers=headers)
        self.assertEqual(content.status_code, 200)
        self.assertEqual(content.get_json()["total_publications"], 1)
        self.assertEqual(content.get_json()["items"][0]["click_rate"], 0.1)
        self.assertEqual(content.get_json()["items"][0]["exposures"], 1000)
        self.assertFalse(content.get_json()["items"][0]["reach_available"])
        self.assertFalse(content.get_json()["items"][0]["is_simulated"])
        self.assertEqual(
            self.client.get(
                "/api/analysis/content", headers=other_headers
            ).get_json()["total_publications"],
            0,
        )
        self.assertEqual(
            self.client.get(
                f"/api/campaigns/{campaign_id}", headers=other_headers
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                f"/api/campaigns/{campaign_id}/publications",
                headers=other_headers,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.put(
                f"/api/publications/{publication_id}/metrics",
                headers=other_headers,
                json={"views": 99},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                f"/api/campaigns/{campaign_id}", headers=other_headers
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                f"/api/campaigns/{campaign_id}/publications",
                headers=other_headers,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.put(
                f"/api/publications/{publication_id}/metrics",
                headers=other_headers,
                json={"views": 99},
            ).status_code,
            404,
        )

        trends_timeseries = BytesIO(json.dumps({
            "interest_over_time": {
                "timeline_data": [{
                    "timestamp": "1761955200",
                    "values": [
                        {"query": topic, "value": "50", "extracted_value": 50}
                        for topic in (
                            "educação financeira",
                            "investimentos",
                            "cartão de crédito",
                            "economia",
                            "planejamento financeiro",
                        )
                    ],
                }, {
                    "timestamp": "1764547200",
                    "values": [
                        {"query": topic, "value": "60", "extracted_value": 60}
                        for topic in (
                            "educação financeira",
                            "investimentos",
                            "cartão de crédito",
                            "economia",
                            "planejamento financeiro",
                        )
                    ],
                }],
            },
        }).encode("utf-8"))
        trends_related = BytesIO(json.dumps({
            "related_queries": {
                "rising": [{"query": "planejamento mensal", "value": "Breakout"}]
            }
        }).encode("utf-8"))
        with patch(
            "src.Application.Service.content_lab_service.urlopen",
            side_effect=[trends_timeseries, trends_related],
        ):
            trends = self.client.get("/api/analysis/topic-trends", headers=headers)
        self.assertEqual(trends.status_code, 200)
        self.assertEqual(trends.get_json()["source"], "serpapi_google_trends")
        self.assertTrue(all(
            topic["source"] == "serpapi_google_trends"
            for topic in trends.get_json()["topics"]
        ))
        self.assertEqual(
            trends.get_json()["related_topics"][0]["query"],
            "planejamento mensal",
        )
        self.assertNotIn("test-serpapi-api-key", json.dumps(trends.get_json()))
        with patch(
            "src.Application.Service.content_lab_service.urlopen",
            side_effect=HTTPError(
                "https://serpapi.com/search.json",
                502,
                "provider error",
                {},
                BytesIO(b'{"error":"unavailable"}'),
            ),
        ):
            provider_error = self.client.get(
                "/api/analysis/topic-trends", headers=headers
            )
        self.assertEqual(provider_error.status_code, 502)
        self.assertEqual(
            provider_error.get_json()["error"], "trends_provider_error"
        )
        self.assertNotIn(
            "test-serpapi-api-key",
            json.dumps(trends.get_json()),
        )
        with patch(
            "src.Application.Service.content_lab_service.urlopen",
            side_effect=HTTPError(
                "https://serpapi.com/search.json",
                502,
                "provider error",
                {},
                BytesIO(b'{"error":"unavailable"}'),
            ),
        ):
            provider_error = self.client.get(
                "/api/analysis/topic-trends", headers=headers
            )
        self.assertEqual(provider_error.status_code, 502)
        self.assertEqual(
            provider_error.get_json()["error"], "trends_provider_error"
        )
        self.app.config["SERPAPI_API_KEY"] = ""
        missing_trends_key = self.client.get(
            "/api/analysis/topic-trends", headers=headers
        )
        self.assertEqual(missing_trends_key.status_code, 503)
        self.app.config["SERPAPI_API_KEY"] = "test-serpapi-api-key"

        experiment_response = self.client.post(
            "/api/content/experiments",
            headers=headers,
            json={
                "title": "CTA educativo",
                "theme": "planejamento financeiro",
                "format": "reels",
                "journey_stage": "awareness",
                "variants": [
                    {"caption": "Descubra dicas para organizar seu orçamento."},
                    {"caption": "Saiba mais e acesse o app para organizar seu orçamento."},
                ],
            },
        )
        self.assertEqual(experiment_response.status_code, 201)
        experiment = experiment_response.get_json()
        self.assertTrue(experiment["is_simulated"])
        self.assertEqual(experiment["status"], "planned")
        self.assertFalse(experiment["results_recorded"])
        self.assertIn("não distribui", experiment["note"])
        self.assertFalse(experiment["results_recorded"])
        self.assertIn("não distribui", experiment["note"])
        self.assertEqual(len(experiment["variants"]), 2)
        self.assertIsNone(experiment["leader"])
        for variant in experiment["variants"]:
            self.assertEqual(variant["impressions"], 0)
            self.assertIsNone(variant["active_user_rate"])
        self.assertEqual(len(self.client.get(
            "/api/content/experiments", headers=headers
        ).get_json()), 1)
        self.assertEqual(self.client.get(
            "/api/content/experiments", headers=other_headers
        ).get_json(), [])
        self.assertEqual(self.client.put(
            f"/api/content/experiments/{experiment['id']}/results",
            headers=other_headers,
            json={"variants": []},
        ).status_code, 404)
        self.assertEqual(CaptionExperiment.query.count(), 1)

        measured = self.client.put(
            f"/api/content/experiments/{experiment['id']}/results",
            headers=headers,
            json={"is_simulated": False, "variants": [
                {
                    "variant_key": "A", "impressions": 1000, "clicks": 100,
                    "downloads": 50, "signups": 20, "active_users": 10,
                },
                {
                    "variant_key": "B", "impressions": 1000, "clicks": 150,
                    "downloads": 60, "signups": 30, "active_users": 15,
                },
            ]},
        )
        self.assertEqual(measured.status_code, 200)
        self.assertEqual(measured.get_json()["status"], "measured")
        self.assertEqual(measured.get_json()["leader"], "B")
        self.assertEqual(
            measured.get_json()["variants"][1]["active_user_rate"], 0.015
        )
        invalid_results = self.client.put(
            f"/api/content/experiments/{experiment['id']}/results",
            headers=headers,
            json={"is_simulated": False, "variants": [
                {
                    "variant_key": "A", "impressions": 1, "clicks": 2,
                    "downloads": 0, "signups": 0, "active_users": 0,
                },
                {
                    "variant_key": "B", "impressions": 1, "clicks": 0,
                    "downloads": 0, "signups": 0, "active_users": 0,
                },
            ]},
        )
        self.assertEqual(invalid_results.status_code, 400)
        zero_denominator_results = self.client.put(
            f"/api/content/experiments/{experiment['id']}/results",
            headers=headers,
            json={"is_simulated": False, "variants": [
                {
                    "variant_key": "A", "impressions": 0, "clicks": 0,
                    "downloads": 0, "signups": 0, "active_users": 0,
                },
                {
                    "variant_key": "B", "impressions": 0, "clicks": 0,
                    "downloads": 0, "signups": 0, "active_users": 0,
                },
            ]},
        )
        self.assertEqual(zero_denominator_results.status_code, 200)
        self.assertEqual(zero_denominator_results.get_json()["status"], "measured")
        self.assertTrue(zero_denominator_results.get_json()["results_recorded"])
        self.assertIsNone(zero_denominator_results.get_json()["leader"])
        for variant in zero_denominator_results.get_json()["variants"]:
            self.assertIsNone(variant["click_rate"])
            self.assertIsNone(variant["download_rate"])
            self.assertIsNone(variant["signup_rate"])
            self.assertIsNone(variant["active_user_rate"])
        self.app.config["GEMINI_API_KEY"] = ""
        generated = self.client.post(
            "/api/content/variations",
            headers=headers,
            json={
                "topic": "planejamento financeiro",
                "format": "carousel",
                "journey_stage": "consideration",
            },
        )
        self.assertEqual(generated.status_code, 200)
        self.assertTrue(generated.get_json()["is_simulated"])
        self.assertEqual(generated.get_json()["generation_mode"], "local_templates")
        self.assertEqual(len(generated.get_json()["variations"]), 3)

        for payload in (
            {},
            {
                "title": "Teste",
                "theme": "economia",
                "format": "reels",
                "journey_stage": "awareness",
                "variants": [{"caption": "Só uma versão"}],
            },
        ):
            invalid = self.client.post(
                "/api/content/experiments", headers=headers, json=payload
            )
            self.assertEqual(invalid.status_code, 400)
        invalid_format = self.client.post(
            "/api/content/experiments",
            headers=headers,
            json={
                "title": "Tipo inválido",
                "theme": "economia",
                "format": [],
                "journey_stage": "awareness",
                "variants": [{"caption": "A"}, {"caption": "B"}],
            },
        )
        self.assertEqual(invalid_format.status_code, 400)
        self.assertEqual(CaptionExperiment.query.count(), 1)

        provider_response = BytesIO(json.dumps({
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({"variations": ["Opção 1", "Opção 2", "Opção 3"]})
                    }]
                }
            }]
        }).encode("utf-8"))
        self.app.config["GEMINI_API_KEY"] = "test-gemini-api-key"
        with patch(
            "src.Application.Service.content_lab_service.urlopen",
            return_value=provider_response,
        ) as generation_request:
            gemini_result = self.client.post(
                "/api/content/variations",
                headers=headers,
                json={
                    "topic": "economia",
                    "format": "image",
                    "journey_stage": "retention",
                },
            )
        self.assertEqual(gemini_result.status_code, 200)
        self.assertEqual(gemini_result.get_json()["generation_mode"], "gemini")
        self.assertEqual(len(gemini_result.get_json()["variations"]), 3)
        outbound_request = generation_request.call_args.args[0]
        generation_payload = json.loads(outbound_request.data.decode("utf-8"))
        self.assertNotIn("lab@example.test", json.dumps(generation_payload))

    def test_instagram_sync_updates_reach_and_engagement_for_owned_publication(self):
        registration = self.client.post("/api/auth/register", json={
            "name": "Analista Instagram",
            "email": "instagram@example.test",
            "password": "senha-segura-123",
        })
        self.assertEqual(registration.status_code, 201)
        login = self.client.post("/api/auth/login", json={
            "email": "instagram@example.test",
            "password": "senha-segura-123",
        })
        headers = {"Authorization": "Bearer " + login.get_json()["access_token"]}
        campaign = self.client.post(
            "/api/campaigns", headers=headers, json={"name": "Instagram real"}
        ).get_json()
        publication = self.client.post(
            f"/api/campaigns/{campaign['id']}/publications",
            headers=headers,
            json={
                "title": "Post conectado",
                "theme": "economia",
                "format": "image",
                "published_at": "2026-03-01T10:00:00",
                "instagram_media_id": "17900000000000000",
            },
        ).get_json()
        self.app.config["INSTAGRAM_ACCESS_TOKEN"] = "test-instagram-token"
        insights_response = BytesIO(json.dumps({
            "data": [
                {"name": "reach", "values": [{"value": 950}]},
                {"name": "views", "values": [{"value": 1200}]},
                {"name": "likes", "values": [{"value": 123}]},
                {"name": "comments", "values": [{"value": 7}]},
                {"name": "shares", "values": [{"value": 5}]},
            ]
        }).encode("utf-8"))
        with patch(
            "src.Application.Service.instagram_insights_service.urlopen",
            return_value=insights_response,
        ) as graph_request:
            response = self.client.post(
                f"/api/publications/{publication['id']}/instagram-sync",
                headers=headers,
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["source"], "instagram_graph_api")
        self.assertEqual(response.get_json()["metrics"]["reach"], 950)
        self.assertEqual(response.get_json()["metrics"]["views"], 1200)
        self.assertEqual(response.get_json()["metrics"]["likes"], 123)
        self.assertEqual(response.get_json()["metrics"]["comments"], 7)
        self.assertEqual(response.get_json()["metrics"]["shares"], 5)
        self.assertEqual(graph_request.call_count, 1)
        outbound_request = graph_request.call_args.args[0]
        self.assertEqual(
            outbound_request.get_header("Authorization"),
            "Bearer test-instagram-token",
        )
        self.assertNotIn("test-instagram-token", outbound_request.full_url)

        with patch(
            "src.Application.Service.instagram_insights_service.urlopen",
            return_value=BytesIO(json.dumps({"data": []}).encode("utf-8")),
        ):
            no_metrics = self.client.post(
                f"/api/publications/{publication['id']}/instagram-sync",
                headers=headers,
            )
        self.assertEqual(no_metrics.status_code, 502)
        self.assertEqual(
            no_metrics.get_json()["error"], "instagram_insights_unavailable"
        )

        invalid_token_response = BytesIO(json.dumps({
            "error": {"code": 190, "message": "invalid token"}
        }).encode("utf-8"))
        with patch(
            "src.Application.Service.instagram_insights_service.urlopen",
            return_value=invalid_token_response,
        ):
            invalid_token = self.client.post(
                f"/api/publications/{publication['id']}/instagram-sync",
                headers=headers,
            )
        self.assertEqual(invalid_token.status_code, 502)
        self.assertEqual(
            invalid_token.get_json()["error"], "instagram_invalid_token"
        )
        self.assertNotIn(
            "test-instagram-token", json.dumps(invalid_token.get_json())
        )

        no_media_id = self.client.post(
            f"/api/campaigns/{campaign['id']}/publications",
            headers=headers,
            json={
                "title": "Sem mídia",
                "theme": "economia",
                "format": "image",
                "published_at": "2026-03-02T10:00:00",
            },
        ).get_json()
        missing_media_id = self.client.post(
            f"/api/publications/{no_media_id['id']}/instagram-sync",
            headers=headers,
        )
        self.assertEqual(missing_media_id.status_code, 400)
        self.assertEqual(
            missing_media_id.get_json()["error"], "missing_media_id"
        )

        demo_campaign = self.client.post(
            "/api/campaigns",
            headers=headers,
            json={"name": "Campanha demonstrativa", "is_simulated": True},
        ).get_json()
        demo_publication = self.client.post(
            f"/api/campaigns/{demo_campaign['id']}/publications",
            headers=headers,
            json={
                "title": "Mídia demonstrativa",
                "theme": "economia",
                "format": "image",
                "published_at": "2026-03-03T10:00:00",
                "instagram_media_id": "17900000000000001",
            },
        ).get_json()
        with patch(
            "src.Application.Service.instagram_insights_service.urlopen"
        ) as graph_request:
            simulated_sync = self.client.post(
                f"/api/publications/{demo_publication['id']}/instagram-sync",
                headers=headers,
            )
        self.assertEqual(simulated_sync.status_code, 400)
        graph_request.assert_not_called()

        self.app.config["INSTAGRAM_ACCESS_TOKEN"] = ""
        not_configured = self.client.post(
            f"/api/publications/{publication['id']}/instagram-sync",
            headers=headers,
        )
        self.assertEqual(not_configured.status_code, 503)
        self.assertEqual(
            not_configured.get_json()["error"], "instagram_not_configured"
        )


if __name__ == "__main__":
    unittest.main()