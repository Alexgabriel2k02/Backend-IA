from flask import current_app

from src.Application.Service.demo_data_service import create_demo_dataset
from src.Infrastructure.Model.user import User
from src.config.data_base import db


class AuthService:
    @staticmethod
    def register(data):
        raw_name = data.get("name")
        raw_email = data.get("email")
        password = data.get("password") or ""
        if not isinstance(raw_name, str) or not isinstance(raw_email, str) or not isinstance(password, str):
            return {"error": "invalid_input", "message": "Nome, e-mail e senha devem ser texto."}, 400
        name = raw_name.strip()
        email = raw_email.strip().lower()
        if not name or "@" not in email or len(password) < 8:
            return {"error": "invalid_input", "message": "Nome, e-mail e senha com ao menos 8 caracteres são obrigatórios."}, 400
        if User.query.filter_by(email=email).first():
            return {"error": "email_exists", "message": "Este e-mail já está cadastrado."}, 409

        user = User(name=name, email=email, role="analyst")
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        if current_app.config["SEED_SAMPLE_DATA_ON_REGISTER"]:
            create_demo_dataset(user.id, random_seed=2026 + user.id)
        db.session.commit()
        return user.to_dict(), 201

    @staticmethod
    def authenticate(email, password):
        if not isinstance(email, str) or not isinstance(password, str):
            return None
        email = email.strip().lower()
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password or ""):
            return None
        return user