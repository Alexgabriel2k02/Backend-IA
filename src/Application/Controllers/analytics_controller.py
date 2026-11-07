from io import BytesIO

from flask import jsonify, request, send_file
from flask_jwt_extended import get_jwt_identity

from src.Application.Service.analytics_service import AnalyticsService


class AnalyticsController:
    @staticmethod
    def _filters():
        return {
            key: request.args.get(key)
            for key in ("format", "theme", "start_date", "end_date")
            if request.args.get(key)
        }

    @staticmethod
    def publications():
        try:
            result = AnalyticsService.publications(
                int(get_jwt_identity()), AnalyticsController._filters()
            )
        except ValueError as error:
            return jsonify({"error": "invalid_filter", "message": str(error)}), 400
        return jsonify(result), 200

    @staticmethod
    def dashboard():
        return jsonify(AnalyticsService.dashboard(int(get_jwt_identity()))), 200

    @staticmethod
    def conversion_funnel():
        return jsonify(AnalyticsService.conversion_funnel(int(get_jwt_identity()))), 200

    @staticmethod
    def breakdown():
        try:
            result = AnalyticsService.breakdown(
                int(get_jwt_identity()), request.args.get("by", "campaign")
            )
        except ValueError as error:
            return jsonify({"error": "invalid_group", "message": str(error)}), 400
        return jsonify(result), 200

    @staticmethod
    def recommendations():
        return jsonify(AnalyticsService.recommendations(int(get_jwt_identity()))), 200

    @staticmethod
    def export_csv():
        try:
            content = AnalyticsService.csv_text(
                int(get_jwt_identity()), AnalyticsController._filters()
            )
        except ValueError as error:
            return jsonify({"error": "invalid_filter", "message": str(error)}), 400
        return send_file(
            BytesIO(content.encode("utf-8-sig")),
            mimetype="text/csv; charset=utf-8",
            as_attachment=True,
            download_name="nexora-publicacoes.csv",
        )