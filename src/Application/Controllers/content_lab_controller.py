from flask import jsonify, request
from flask_jwt_extended import get_jwt_identity

from src.Application.Service.content_lab_service import (
    ContentLabError,
    ContentLabService,
    FORMATS,
    JOURNEY_STAGES,
)
from src.Application.Service.instagram_insights_service import (
    InstagramInsightsError,
    InstagramInsightsService,
)


class ContentLabController:
    @staticmethod
    def performance():
        return jsonify(ContentLabService.performance(int(get_jwt_identity()))), 200

    @staticmethod
    def topic_trends():
        try:
            result = ContentLabService.topic_trends(int(get_jwt_identity()))
        except ContentLabError as error:
            return jsonify({"error": error.error, "message": str(error)}), error.status_code
        return jsonify(result), 200

    @staticmethod
    def experiments():
        if request.method == "GET":
            return jsonify(ContentLabService.experiments(int(get_jwt_identity()))), 200

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return ContentLabController._invalid("Envie um objeto JSON válido.")
        title = data.get("title")
        theme = data.get("theme")
        format_name = data.get("format")
        stage = data.get("journey_stage")
        variants = data.get("variants")
        if (
            not isinstance(title, str) or not title.strip() or len(title.strip()) > 120
            or not isinstance(theme, str) or not theme.strip() or len(theme.strip()) > 100
            or not isinstance(format_name, str) or format_name not in FORMATS
            or not isinstance(stage, str) or stage not in JOURNEY_STAGES
            or not isinstance(variants, list) or len(variants) != 2
            or any(
                not isinstance(item, dict)
                or not isinstance(item.get("caption"), str)
                or not item["caption"].strip()
                or len(item["caption"].strip()) > 2000
                for item in variants
            )
        ):
            return ContentLabController._invalid(
                "Informe título, tema, formato, etapa e exatamente duas legendas válidas."
            )
        experiment = ContentLabService.create_experiment(
            int(get_jwt_identity()), data
        )
        return jsonify(experiment), 201

    @staticmethod
    def generate_variations():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return ContentLabController._invalid("Envie um objeto JSON válido.")
        topic = data.get("topic")
        stage = data.get("journey_stage")
        format_name = data.get("format")
        if (
            not isinstance(topic, str) or not topic.strip() or len(topic.strip()) > 100
            or not isinstance(stage, str) or stage not in JOURNEY_STAGES
            or not isinstance(format_name, str) or format_name not in FORMATS
        ):
            return ContentLabController._invalid(
                "Informe um tema de até 100 caracteres, formato e etapa válidos."
            )
        try:
            result = ContentLabService.generate_variations(data)
        except ContentLabError as error:
            return jsonify({"error": error.error, "message": str(error)}), error.status_code
        return jsonify(result), 200

    @staticmethod
    def record_experiment_results(experiment_id):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return ContentLabController._invalid("Envie um objeto JSON válido.")
        try:
            result = ContentLabService.record_experiment_results(
                int(get_jwt_identity()), experiment_id, data
            )
        except ContentLabError as error:
            return jsonify({"error": error.error, "message": str(error)}), error.status_code
        return jsonify(result), 200

    @staticmethod
    def sync_instagram_metrics(publication_id):
        try:
            result = InstagramInsightsService.sync_publication(
                publication_id, int(get_jwt_identity())
            )
        except InstagramInsightsError as error:
            return jsonify({"error": error.error, "message": str(error)}), error.status_code
        return jsonify(result), 200

    @staticmethod
    def _invalid(message):
        return jsonify({"error": "invalid_input", "message": message}), 400
