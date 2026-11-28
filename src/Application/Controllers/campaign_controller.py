from flask import jsonify, request
from flask_jwt_extended import get_jwt_identity

from src.Application.Service.campaign_service import CampaignService
from src.Infrastructure.Model.campaign import Campaign
from src.Infrastructure.Model.conversion import Conversion
from src.Infrastructure.Model.metric import Metric


class CampaignController:
    @staticmethod
    def list_campaigns():
        return jsonify(CampaignService.list_campaigns(int(get_jwt_identity()))), 200

    @staticmethod
    def create_campaign():
        result, status = CampaignService.create_campaign(
            request.get_json(silent=True) or {}, int(get_jwt_identity())
        )
        return jsonify(result), status

    @staticmethod
    def get_campaign(campaign_id):
        campaign = CampaignService.get_campaign(campaign_id, int(get_jwt_identity()))
        if not campaign:
            return jsonify({"error": "not_found", "message": "Campanha não encontrada."}), 404
        return jsonify(campaign.to_dict()), 200

    @staticmethod
    def update_campaign(campaign_id):
        result, status = CampaignService.update_campaign(
            campaign_id, request.get_json(silent=True) or {}, int(get_jwt_identity())
        )
        return jsonify(result), status

    @staticmethod
    def delete_campaign(campaign_id):
        result, status = CampaignService.delete_campaign(campaign_id, int(get_jwt_identity()))
        return jsonify(result), status

    @staticmethod
    def list_publications(campaign_id):
        publications = CampaignService.list_publications(campaign_id, int(get_jwt_identity()))
        if publications is None:
            return jsonify({"error": "not_found", "message": "Campanha não encontrada."}), 404
        return jsonify(publications), 200

    @staticmethod
    def create_publication(campaign_id):
        result, status = CampaignService.create_publication(
            campaign_id, request.get_json(silent=True) or {}, int(get_jwt_identity())
        )
        return jsonify(result), status

    @staticmethod
    def update_publication(publication_id):
        result, status = CampaignService.update_publication_data(
            publication_id, request.get_json(silent=True) or {}, int(get_jwt_identity())
        )
        return jsonify(result), status

    @staticmethod
    def delete_publication(publication_id):
        result, status = CampaignService.delete_publication(publication_id, int(get_jwt_identity()))
        return jsonify(result), status

    @staticmethod
    def update_metrics(publication_id):
        result, status = CampaignService.save_counts(
            Metric,
            publication_id,
            request.get_json(silent=True) or {},
            int(get_jwt_identity()),
            ("views", "reach", "likes", "comments", "shares", "clicks"),
        )
        return jsonify(result), status

    @staticmethod
    def update_conversions(publication_id):
        result, status = CampaignService.save_counts(
            Conversion,
            publication_id,
            request.get_json(silent=True) or {},
            int(get_jwt_identity()),
            ("downloads", "signups", "active_users"),
        )
        return jsonify(result), status