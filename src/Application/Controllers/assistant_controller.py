from flask import current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity

from src.Application.Service.assistant_service import AssistantService, AssistantServiceError


class AssistantController:
    @staticmethod
    def chat():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({
                "error": "invalid_input",
                "message": "Envie um objeto JSON com o campo message.",
            }), 400

        message = data.get("message")
        if not isinstance(message, str) or not message.strip():
            return jsonify({
                "error": "invalid_input",
                "message": "A mensagem deve ser um texto não vazio.",
            }), 400
        message = message.strip()
        if len(message) > current_app.config["ASSISTANT_MAX_MESSAGE_LENGTH"]:
            return jsonify({
                "error": "message_too_long",
                "message": (
                    "A mensagem deve ter no máximo "
                    f"{current_app.config['ASSISTANT_MAX_MESSAGE_LENGTH']} caracteres."
                ),
            }), 400

        try:
            answer = AssistantService.answer(int(get_jwt_identity()), message)
        except AssistantServiceError as error:
            return jsonify({"error": error.error, "message": str(error)}), error.status_code

        return jsonify({"answer": answer}), 200
