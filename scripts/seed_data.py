import os
import random
from datetime import date, datetime, timedelta

from src.Infrastructure.Model import Campaign, Conversion, Metric, Publication, User
from src.config.data_base import db
from src.routes import create_app

app = create_app()
randomizer = random.Random(2026)
themes = [
    "educacao financeira",
    "investimentos",
    "cartao de credito",
    "economia",
    "planejamento financeiro",
    "organizacao financeira",
]
formats = ["reels", "carousel", "image"]
format_multiplier = {"reels": 1.25, "carousel": 1.0, "image": 0.82}
theme_multiplier = {
    "educacao financeira": 1.08,
    "investimentos": 1.12,
    "cartao de credito": 0.94,
    "economia": 0.9,
    "planejamento financeiro": 1.16,
    "organizacao financeira": 1.04,
}


def bounded_count(value, upper):
    return max(0, min(int(value), int(upper)))


with app.app_context():
    db.create_all()
    demo_email = os.getenv("DEMO_EMAIL", "demo@nexora.local").strip().lower()
    user = User.query.filter_by(email=demo_email).first()
    if user and Campaign.query.filter_by(created_by=user.id).first():
        print("Dados de demonstração já existem; nada foi alterado.")
    else:
        if not user:
            user = User(name="Analista Nexora (demo)", email=demo_email, role="analyst")
            user.set_password(os.getenv("DEMO_PASSWORD", "Nexora@12345"))
            db.session.add(user)
            db.session.flush()

        campaign_ids = []
        for index in range(6):
            first_month = index * 2 + 1
            start = date(2025, first_month, 1)
            end_month = min(first_month + 1, 12)
            end_day = 31 if end_month in {1, 3, 5, 7, 8, 10, 12} else 30
            if end_month == 2:
                end_day = 28
            campaign = Campaign(
                name=f"Campanha simulada {index + 1:02d}",
                description="Base sintética acadêmica. Não representa dados de qualquer instituição financeira.",
                start_date=start,
                end_date=date(2025, end_month, end_day),
                status="completed",
                is_simulated=True,
                created_by=user.id,
            )
            db.session.add(campaign)
            db.session.flush()
            campaign_ids.append((campaign, first_month, end_month))

        for campaign, first_month, end_month in campaign_ids:
            for post_index in range(20):
                content_format = randomizer.choice(formats)
                theme = randomizer.choice(themes)
                year = 2025
                month = randomizer.randint(first_month, end_month)
                max_day = 28
                published_at = datetime(year, month, randomizer.randint(1, max_day), randomizer.randint(8, 20))
                views = randomizer.randint(2500, 52000)
                multiplier = format_multiplier[content_format] * theme_multiplier[theme]
                likes = bounded_count(views * randomizer.uniform(0.025, 0.095), views)
                comments = bounded_count(views * randomizer.uniform(0.001, 0.012), views)
                shares = bounded_count(views * randomizer.uniform(0.002, 0.018) * multiplier, views)
                clicks = bounded_count(views * randomizer.uniform(0.008, 0.035) * multiplier, views)
                downloads = bounded_count(clicks * randomizer.uniform(0.18, 0.62), clicks)
                signups = bounded_count(downloads * randomizer.uniform(0.22, 0.72), downloads)
                active_users = bounded_count(signups * randomizer.uniform(0.28, 0.82), signups)
                publication = Publication(
                    campaign_id=campaign.id,
                    title=f"Conteudo {post_index + 1:02d} - {theme.title()}",
                    theme=theme,
                    format=content_format,
                    caption="Legenda ficticia para demonstracao academica.",
                    published_at=published_at,
                )
                db.session.add(publication)
                db.session.flush()
                db.session.add(Metric(
                    publication_id=publication.id,
                    views=views,
                    likes=likes,
                    comments=comments,
                    shares=shares,
                    clicks=clicks,
                ))
                db.session.add(Conversion(
                    publication_id=publication.id,
                    downloads=downloads,
                    signups=signups,
                    active_users=active_users,
                ))

        db.session.commit()
        print("Dados sintéticos inseridos: 6 campanhas e 120 publicações.")
        print(f"Usuário demo: {demo_email}")
        print("Defina DEMO_PASSWORD antes de executar para alterar a senha padrão de demonstração.")