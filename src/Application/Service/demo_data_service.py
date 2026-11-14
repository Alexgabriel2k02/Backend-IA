import random
from datetime import date, datetime

from src.Infrastructure.Model import Campaign, Conversion, Metric, Publication
from src.config.data_base import db


THEMES = [
    "educacao financeira",
    "investimentos",
    "cartao de credito",
    "economia",
    "planejamento financeiro",
    "organizacao financeira",
]
FORMATS = ["reels", "carousel", "image"]
FORMAT_MULTIPLIER = {"reels": 1.25, "carousel": 1.0, "image": 0.82}
THEME_MULTIPLIER = {
    "educacao financeira": 1.08,
    "investimentos": 1.12,
    "cartao de credito": 0.94,
    "economia": 0.9,
    "planejamento financeiro": 1.16,
    "organizacao financeira": 1.04,
}


def _bounded_count(value, upper):
    return max(0, min(int(value), int(upper)))


def create_demo_dataset(user_id, random_seed=2026):
    if Campaign.query.filter_by(created_by=user_id, is_simulated=True).first():
        return False

    randomizer = random.Random(random_seed)
    campaign_periods = []
    for index in range(6):
        first_month = index * 2 + 1
        start = date(2025, first_month, 1)
        end_month = min(first_month + 1, 12)
        end_day = 31 if end_month in {1, 3, 5, 7, 8, 10, 12} else 30
        if end_month == 2:
            end_day = 28
        campaign = Campaign(
            name=f"Campanha simulada {index + 1:02d}",
            description="Dados fictícios para demonstração; edite ou remova quando quiser.",
            start_date=start,
            end_date=date(2025, end_month, end_day),
            status="completed",
            is_simulated=True,
            created_by=user_id,
        )
        db.session.add(campaign)
        campaign_periods.append((campaign, first_month, end_month))

    for campaign, first_month, end_month in campaign_periods:
        for post_index in range(20):
            content_format = randomizer.choice(FORMATS)
            theme = randomizer.choice(THEMES)
            month = randomizer.randint(first_month, end_month)
            published_at = datetime(
                2025,
                month,
                randomizer.randint(1, 28),
                randomizer.randint(8, 20),
            )
            views = randomizer.randint(2500, 52000)
            multiplier = FORMAT_MULTIPLIER[content_format] * THEME_MULTIPLIER[theme]
            likes = _bounded_count(views * randomizer.uniform(0.025, 0.095), views)
            comments = _bounded_count(views * randomizer.uniform(0.001, 0.012), views)
            shares = _bounded_count(
                views * randomizer.uniform(0.002, 0.018) * multiplier, views
            )
            clicks = _bounded_count(
                views * randomizer.uniform(0.008, 0.035) * multiplier, views
            )
            downloads = _bounded_count(
                clicks * randomizer.uniform(0.18, 0.62), clicks
            )
            signups = _bounded_count(
                downloads * randomizer.uniform(0.22, 0.72), downloads
            )
            active_users = _bounded_count(
                signups * randomizer.uniform(0.28, 0.82), signups
            )
            publication = Publication(
                campaign=campaign,
                title=f"Conteudo {post_index + 1:02d} - {theme.title()}",
                theme=theme,
                format=content_format,
                caption="Legenda fictícia para demonstração acadêmica.",
                published_at=published_at,
            )
            db.session.add(publication)
            db.session.add(Metric(
                publication=publication,
                views=views,
                likes=likes,
                comments=comments,
                shares=shares,
                clicks=clicks,
            ))
            db.session.add(Conversion(
                publication=publication,
                downloads=downloads,
                signups=signups,
                active_users=active_users,
            ))
    return True
