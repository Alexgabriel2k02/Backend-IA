import os

from src.Application.Service.demo_data_service import create_demo_dataset
from src.Infrastructure.Model import User
from src.config.data_base import db
from src.routes import create_app


app = create_app()

with app.app_context():
    demo_email = os.getenv("DEMO_EMAIL", "demo@nexora.local").strip().lower()
    user = User.query.filter_by(email=demo_email).first()
    if not user:
        demo_password = os.getenv("DEMO_PASSWORD")
        if not demo_password:
            raise SystemExit(
                "Defina DEMO_PASSWORD para criar a conta de demonstração."
            )
        user = User(name="Analista Nexora (demo)", email=demo_email, role="analyst")
        user.set_password(demo_password)
        db.session.add(user)
        db.session.flush()

    if create_demo_dataset(user.id):
        db.session.commit()
        print("Dados sintéticos inseridos: 6 campanhas e 120 publicações.")
        print(f"Usuário demo: {demo_email}")
    else:
        print("Dados de demonstração já existem; nada foi alterado.")
