from flask import jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity

from src.Application.Service.auth_service import AuthService
from src.Infrastructure.Model.user import User


class AuthController:
    @staticmethod
    def register():
        result, status = AuthService.register(request.get_json(silent=True) or {})
        return jsonify(result), status

    @staticmethod
    def login():
        data = request.get_json(silent=True) or {}
        user = AuthService.authenticate(data.get("email"), data.get("password"))
        if not user:
            return jsonify({"error": "invalid_credentials", "message": "E-mail ou senha inválidos."}), 401
        token = create_access_token(identity=str(user.id))
        return jsonify({"access_token": token, "user": user.to_dict()}), 200

    @staticmethod
    def current_user():
        user = User.query.get(int(get_jwt_identity()))
        if not user:
            return jsonify({"error": "not_found", "message": "Usuário não encontrado."}), 404
        return jsonify(user.to_dict()), 200