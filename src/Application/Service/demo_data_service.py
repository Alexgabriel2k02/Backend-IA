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
LEGACY_DEMO_CAPTION = "Legenda fictícia para demonstração acadêmica."
CAPTION_HOOKS = [
    "Descubra um passo para entender {theme}.",
    "Aprenda conceitos básicos sobre {theme}.",
    "Como começar a refletir sobre {theme}.",
    "Dicas educativas para conversar sobre {theme}.",
    "Saiba mais sobre {theme} com este conteúdo.",
]
CAPTION_CALLS_TO_ACTION = [
    "Salve para consultar depois.",
    "Confira outros conteúdos educativos.",
    "Conheça o app e avalie os recursos disponíveis.",
    "Compartilhe com alguém que gostaria de aprender.",
]


def upgrade_legacy_demo_captions():
    publications = (
        Publication.query.join(Campaign)
        .filter(
            Campaign.is_simulated.is_(True),
            Publication.caption == LEGACY_DEMO_CAPTION,
        )
        .order_by(Publication.id)
        .all()
    )
    for publication in publications:
        seed = publication.campaign.created_by * 1009 + publication.id * 7919
        randomizer = random.Random(seed)
        publication.caption = (
            f"{randomizer.choice(CAPTION_HOOKS).format(theme=publication.theme)} "
            f"{randomizer.choice(CAPTION_CALLS_TO_ACTION)}"
        )
    if publications:
        db.session.commit()
    return len(publications)


def seed_demo_performance(user_id=None):
    query = (
        Publication.query.join(Campaign)
        .filter(Campaign.is_simulated.is_(True))
        .order_by(Publication.id)
    )
    if user_id is not None:
        query = query.filter(Campaign.created_by == user_id)

    seeded = 0
    for publication in query.all():
        campaign = publication.campaign
        randomizer = random.Random(campaign.created_by * 1_000_003 + publication.id * 7_919)
        metric = publication.metric
        if metric is None:
            reach = randomizer.randint(2_500, 25_000)
            metric = Metric(
                publication_id=publication.id,
                reach=reach,
                reach_available=True,
                views=round(reach * randomizer.uniform(1.05, 1.65)),
                likes=round(reach * randomizer.uniform(0.02, 0.11)),
                comments=round(reach * randomizer.uniform(0.001, 0.015)),
                shares=round(reach * randomizer.uniform(0.001, 0.01)),
                clicks=max(1, round(reach * randomizer.uniform(0.012, 0.065))),
            )
            db.session.add(metric)
            publication.metric = metric
            seeded += 1

        if publication.conversion is None:
            downloads = round(metric.clicks * randomizer.uniform(0.35, 0.8))
            signups = round(downloads * randomizer.uniform(0.35, 0.8))
            active_users = round(signups * randomizer.uniform(0.4, 0.9))
            conversion = Conversion(
                publication_id=publication.id,
                downloads=downloads,
                signups=signups,
                active_users=active_users,
            )
            db.session.add(conversion)
            publication.conversion = conversion
            seeded += 1

    return seeded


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
            caption = (
                f"{randomizer.choice(CAPTION_HOOKS).format(theme=theme)} "
                f"{randomizer.choice(CAPTION_CALLS_TO_ACTION)}"
            )
            publication = Publication(
                campaign=campaign,
                title=f"Conteudo {post_index + 1:02d} - {theme.title()}",
                theme=theme,
                format=content_format,
                caption=caption,
                published_at=published_at,
            )
            db.session.add(publication)
    db.session.flush()
    seed_demo_performance(user_id)
    return True
