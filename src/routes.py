import os
import secrets

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, jwt_required
from sqlalchemy import event, inspect, text
from sqlalchemy.engine import make_url

from src.Application.Controllers.analytics_controller import AnalyticsController
from src.Application.Controllers.assistant_controller import AssistantController
from src.Application.Controllers.auth_controller import AuthController
from src.Application.Controllers.campaign_controller import CampaignController
from src.Application.Controllers.content_lab_controller import ContentLabController
from src.Application.Service.demo_data_service import (
    seed_demo_performance,
    upgrade_legacy_demo_captions,
)
from src.Infrastructure.Model import CaptionExperiment, CaptionVariant
from src.config.data_base import db

load_dotenv()


def _enable_sqlite_foreign_keys(connection, _):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _environment_bool(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"{name} deve ser true ou false.")


def _upgrade_content_insights_schema():
    additions = {
        "publicacoes": {"instagram_media_id": "VARCHAR(100)"},
        "metricas": {
            "reach": "INTEGER NOT NULL DEFAULT 0",
            "reach_available": "BOOLEAN NOT NULL DEFAULT FALSE",
        },
        "caption_experiments": {
            "results_recorded": "BOOLEAN NOT NULL DEFAULT FALSE",
        },
    }
    inspector = inspect(db.engine)
    with db.engine.begin() as connection:
        for table, columns in additions.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(text(
                        f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                    ))
                    if table == "metricas" and name == "reach_available":
                        connection.execute(text(
                            "UPDATE metricas SET reach_available = "
                            "CASE WHEN reach > 0 THEN TRUE ELSE FALSE END"
                        ))
                    if table == "caption_experiments" and name == "results_recorded":
                        connection.execute(text(
                            "UPDATE caption_experiments SET results_recorded = TRUE "
                            "WHERE id IN (SELECT experiment_id FROM caption_variants "
                            "WHERE impressions > 0 OR clicks > 0 OR downloads > 0 "
                            "OR signups > 0 OR active_users > 0)"
                        ))


def create_app(test_config=None):
    app = Flask(__name__)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.from_mapping(
        APP_ENV=os.getenv("APP_ENV", "development"),
        SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY") or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL") or "sqlite:///nexora.db",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
        JWT_ACCESS_TOKEN_EXPIRES=3600,
        GEMINI_API_KEY=os.getenv("GEMINI_API_KEY"),
        GEMINI_MODEL=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        SERPAPI_API_KEY=os.getenv("SERPAPI_API_KEY"),
        INSTAGRAM_ACCESS_TOKEN=os.getenv("INSTAGRAM_ACCESS_TOKEN"),
        INSTAGRAM_GRAPH_VERSION=os.getenv("INSTAGRAM_GRAPH_VERSION", "v27.0"),
        ASSISTANT_MAX_MESSAGE_LENGTH=2000,
        SEED_SAMPLE_DATA_ON_REGISTER=_environment_bool(
            "SEED_SAMPLE_DATA_ON_REGISTER", True
        ),
        CORS_ORIGINS=os.getenv(
            "CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
        ),
    )
    if test_config:
        app.config.update(test_config)

    if app.config["APP_ENV"].lower() == "production":
        missing_secrets = [
            name for name in ("SECRET_KEY", "JWT_SECRET_KEY")
            if not (
                os.getenv(name)
                or (test_config and test_config.get(name))
            )
        ]
        if missing_secrets:
            raise RuntimeError(
                "Em produção, configure SECRET_KEY e JWT_SECRET_KEY como variáveis "
                "de ambiente."
            )

    database_url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if (
        database_url.get_backend_name() == "sqlite"
        and database_url.database
        and database_url.database != ":memory:"
        and not os.path.isabs(database_url.database)
    ):
        app.config["SQLALCHEMY_DATABASE_URI"] = str(
            database_url.set(
                database=os.path.join(app.instance_path, database_url.database)
            )
        )

    db.init_app(app)
    with app.app_context():
        if db.engine.dialect.name == "sqlite":
            event.listen(db.engine, "connect", _enable_sqlite_foreign_keys)
        db.create_all()
        _upgrade_content_insights_schema()
        upgrade_legacy_demo_captions()
        if seed_demo_performance():
            db.session.commit()

    JWTManager(app)

    origins = [
        origin.strip()
        for origin in app.config["CORS_ORIGINS"].split(",")
        if origin.strip()
    ]
    CORS(app, resources={r"/api/*": {"origins": origins}})

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "service": "nexora-analytics-api"}), 200

    app.add_url_rule("/api/auth/register", view_func=AuthController.register, methods=["POST"])
    app.add_url_rule("/api/auth/login", view_func=AuthController.login, methods=["POST"])
    app.add_url_rule(
        "/api/auth/me", view_func=jwt_required()(AuthController.current_user), methods=["GET"]
    )

    app.add_url_rule(
        "/api/campaigns", view_func=jwt_required()(CampaignController.list_campaigns), methods=["GET"]
    )
    app.add_url_rule(
        "/api/campaigns", view_func=jwt_required()(CampaignController.create_campaign), methods=["POST"]
    )
    app.add_url_rule(
        "/api/campaigns/<int:campaign_id>",
        view_func=jwt_required()(CampaignController.get_campaign), methods=["GET"],
    )
    app.add_url_rule(
        "/api/campaigns/<int:campaign_id>",
        view_func=jwt_required()(CampaignController.update_campaign), methods=["PUT"],
    )
    app.add_url_rule(
        "/api/campaigns/<int:campaign_id>",
        view_func=jwt_required()(CampaignController.delete_campaign), methods=["DELETE"],
    )
    app.add_url_rule(
        "/api/campaigns/<int:campaign_id>/publications",
        view_func=jwt_required()(CampaignController.list_publications), methods=["GET"],
    )
    app.add_url_rule(
        "/api/campaigns/<int:campaign_id>/publications",
        view_func=jwt_required()(CampaignController.create_publication), methods=["POST"],
    )
    app.add_url_rule(
        "/api/publications/<int:publication_id>",
        view_func=jwt_required()(CampaignController.update_publication), methods=["PUT"],
    )
    app.add_url_rule(
        "/api/publications/<int:publication_id>",
        view_func=jwt_required()(CampaignController.delete_publication), methods=["DELETE"],
    )
    app.add_url_rule(
        "/api/publications/<int:publication_id>/metrics",
        view_func=jwt_required()(CampaignController.update_metrics), methods=["PUT"],
    )
    app.add_url_rule(
        "/api/publications/<int:publication_id>/conversions",
        view_func=jwt_required()(CampaignController.update_conversions), methods=["PUT"],
    )
    app.add_url_rule(
        "/api/publications/<int:publication_id>/instagram-sync",
        view_func=jwt_required()(ContentLabController.sync_instagram_metrics),
        methods=["POST"],
    )

    app.add_url_rule(
        "/api/publications", view_func=jwt_required()(AnalyticsController.publications), methods=["GET"]
    )
    app.add_url_rule(
        "/api/dashboard", view_func=jwt_required()(AnalyticsController.dashboard), methods=["GET"]
    )
    app.add_url_rule(
        "/api/analysis/conversion",
        view_func=jwt_required()(AnalyticsController.conversion_funnel), methods=["GET"],
    )
    app.add_url_rule(
        "/api/analysis/breakdown",
        view_func=jwt_required()(AnalyticsController.breakdown), methods=["GET"],
    )
    app.add_url_rule(
        "/api/recommendations",
        view_func=jwt_required()(AnalyticsController.recommendations), methods=["GET"],
    )
    app.add_url_rule(
        "/api/reports/publications.csv",
        view_func=jwt_required()(AnalyticsController.export_csv), methods=["GET"],
    )
    app.add_url_rule(
        "/api/assistant/chat",
        view_func=jwt_required()(AssistantController.chat), methods=["POST"],
    )
    app.add_url_rule(
        "/api/analysis/content",
        view_func=jwt_required()(ContentLabController.performance), methods=["GET"],
    )
    app.add_url_rule(
        "/api/analysis/topic-trends",
        view_func=jwt_required()(ContentLabController.topic_trends), methods=["GET"],
    )
    app.add_url_rule(
        "/api/content/experiments",
        view_func=jwt_required()(ContentLabController.experiments), methods=["GET", "POST"],
    )
    app.add_url_rule(
        "/api/content/experiments/<int:experiment_id>/results",
        view_func=jwt_required()(ContentLabController.record_experiment_results),
        methods=["PUT"],
    )
    app.add_url_rule(
        "/api/content/variations",
        view_func=jwt_required()(ContentLabController.generate_variations), methods=["POST"],
    )

    return app