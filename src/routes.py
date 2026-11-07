import os

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, jwt_required

from src.Application.Controllers.analytics_controller import AnalyticsController
from src.Application.Controllers.auth_controller import AuthController
from src.Application.Controllers.campaign_controller import CampaignController
from src.config.data_base import db

load_dotenv()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY", "local-development-only"),
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY", "local-jwt-development-only"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///nexora.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_ACCESS_TOKEN_EXPIRES=3600,
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    JWTManager(app)

    origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
    CORS(app, resources={r"/api/*": {"origins": origins.split(",")}})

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

    return app