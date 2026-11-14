import os
import secrets

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, jwt_required
from sqlalchemy import event
from sqlalchemy.engine import make_url

from src.Application.Controllers.analytics_controller import AnalyticsController
from src.Application.Controllers.assistant_controller import AssistantController
from src.Application.Controllers.auth_controller import AuthController
from src.Application.Controllers.campaign_controller import CampaignController
from src.config.data_base import db

load_dotenv()


def _enable_sqlite_foreign_keys(connection, _):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_app(test_config=None):
    app = Flask(__name__)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY") or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL") or "sqlite:///nexora.db",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_ACCESS_TOKEN_EXPIRES=3600,
        GEMINI_API_KEY=os.getenv("GEMINI_API_KEY"),
        GEMINI_MODEL=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        ASSISTANT_MAX_MESSAGE_LENGTH=2000,
        SEED_SAMPLE_DATA_ON_REGISTER=True,
        CORS_ORIGINS=os.getenv(
            "CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
        ),
    )
    if test_config:
        app.config.update(test_config)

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

    return app