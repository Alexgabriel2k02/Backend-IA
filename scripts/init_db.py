from src.Infrastructure.Model import Campaign, Conversion, Metric, Publication, User
from src.config.data_base import db
from src.routes import create_app

app = create_app()

with app.app_context():
    db.create_all()
    print("Schema Nexora Analytics criado.")