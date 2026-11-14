from src.Application.Service.demo_data_service import create_demo_dataset
from src.Infrastructure.Model import Campaign, User
from src.config.data_base import db
from src.routes import create_app


app = create_app()

with app.app_context():
    users = User.query.order_by(User.id).all()
    seeded = 0
    skipped = 0

    for user in users:
        if Campaign.query.filter_by(created_by=user.id).first():
            skipped += 1
            continue
        if create_demo_dataset(user.id, random_seed=2026 + user.id):
            seeded += 1

    if seeded:
        db.session.commit()
    print(f"Contas preenchidas: {seeded}; contas preservadas: {skipped}.")
