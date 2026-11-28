from datetime import date, datetime, time, timedelta

import pandas as pd

from src.Infrastructure.Model.campaign import Campaign
from src.Infrastructure.Model.conversion import Conversion
from src.Infrastructure.Model.metric import Metric
from src.Infrastructure.Model.publication import Publication


class AnalyticsService:
    COLUMNS = [
        "publication_id", "campaign_id", "campaign_name", "is_simulated",
        "data_source", "has_metrics", "has_conversions", "title", "theme", "format",
        "published_at", "views", "likes", "comments", "shares", "reach",
        "reach_available", "exposures", "clicks", "downloads", "signups",
        "active_users",
    ]

    @staticmethod
    def _frame(user_id, filters=None):
        filters = filters or {}
        query = (
            db_query()
            .filter(Campaign.created_by == user_id)
        )
        if filters.get("format"):
            query = query.filter(Publication.format == filters["format"].strip().lower())
        if filters.get("theme"):
            query = query.filter(Publication.theme.ilike(f"%{filters['theme'].strip()}%"))
        try:
            if filters.get("start_date"):
                start = date.fromisoformat(filters["start_date"])
                query = query.filter(Publication.published_at >= datetime.combine(start, time.min))
            if filters.get("end_date"):
                end = date.fromisoformat(filters["end_date"]) + timedelta(days=1)
                query = query.filter(Publication.published_at < datetime.combine(end, time.min))
        except (TypeError, ValueError) as error:
            raise ValueError("Datas de filtro devem usar o formato AAAA-MM-DD.") from error

        rows = []
        for publication, campaign, metric, conversion in query.all():
            rows.append({
                "publication_id": publication.id,
                "campaign_id": campaign.id,
                "campaign_name": campaign.name,
                "is_simulated": campaign.is_simulated,
                "data_source": (
                    "simulated" if campaign.is_simulated
                    else "recorded" if metric is not None or conversion is not None
                    else "unmeasured"
                ),
                "has_metrics": metric is not None,
                "has_conversions": conversion is not None,
                "title": publication.title,
                "theme": publication.theme,
                "format": publication.format,
                "published_at": publication.published_at,
                "views": metric.views if metric else 0,
                "reach": (
                    metric.reach
                    if metric and metric.reach_available
                    else 0
                ),
                "reach_available": bool(metric and metric.reach_available),
                "exposures": (
                    metric.reach
                    if metric and metric.reach_available
                    else metric.views if metric else 0
                ),
                "likes": metric.likes if metric else 0,
                "comments": metric.comments if metric else 0,
                "shares": metric.shares if metric else 0,
                "clicks": metric.clicks if metric else 0,
                "downloads": conversion.downloads if conversion else 0,
                "signups": conversion.signups if conversion else 0,
                "active_users": conversion.active_users if conversion else 0,
            })
        return pd.DataFrame(rows, columns=AnalyticsService.COLUMNS)

    @staticmethod
    def publications(user_id, filters=None):
        frame = AnalyticsService._frame(user_id, filters)
        if frame.empty:
            return []
        frame = frame.sort_values("published_at", ascending=False)
        frame["published_at"] = frame["published_at"].map(lambda value: value.isoformat())
        return frame.to_dict(orient="records")

    @staticmethod
    def dashboard(user_id):
        frame = AnalyticsService._frame(user_id)
        data_sources = {
            "simulated_publications": int(frame["is_simulated"].sum()),
            "recorded_publications": int(
                (frame["data_source"] == "recorded").sum()
            ),
            "unmeasured_publications": int(
                (frame["data_source"] == "unmeasured").sum()
            ),
        }
        totals = {
            "publications": int(len(frame)),
            "views": int(frame["views"].sum()),
            "reach": int(frame["reach"].sum()),
            "likes": int(frame["likes"].sum()),
            "comments": int(frame["comments"].sum()),
            "shares": int(frame["shares"].sum()),
            "clicks": int(frame["clicks"].sum()),
            "downloads": int(frame["downloads"].sum()),
            "signups": int(frame["signups"].sum()),
            "active_users": int(frame["active_users"].sum()),
            "campaigns": int(Campaign.query.filter_by(created_by=user_id).count()),
            "exposures": int(frame["exposures"].sum()),
        }
        if frame.empty:
            return {"totals": totals, "monthly": [], "data_sources": data_sources}
        frame["month"] = pd.to_datetime(frame["published_at"]).dt.to_period("M").astype(str)
        monthly = frame.groupby("month", as_index=False)[
            ["views", "reach", "likes", "shares", "clicks", "downloads", "signups", "active_users"]
        ].sum()
        return {
            "totals": totals,
            "monthly": monthly.to_dict(orient="records"),
            "data_sources": data_sources,
        }

    @staticmethod
    def conversion_funnel(user_id):
        frame = AnalyticsService._frame(user_id)
        exposures = int(frame["exposures"].sum())
        clicks = int(frame["clicks"].sum())
        downloads = int(frame["downloads"].sum())
        signups = int(frame["signups"].sum())
        active_users = int(frame["active_users"].sum())

        def rate(current, previous):
            return round(current / previous, 4) if previous else None

        return {
            "stages": [
                {"name": "views", "count": exposures, "conversion_from_previous": None},
                {"name": "clicks", "count": clicks, "conversion_from_previous": rate(clicks, exposures)},
                {"name": "downloads", "count": downloads, "conversion_from_previous": rate(downloads, clicks)},
                {"name": "signups", "count": signups, "conversion_from_previous": rate(signups, downloads)},
                {"name": "active_users", "count": active_users, "conversion_from_previous": rate(active_users, signups)},
            ],
            "note": (
                "Exposições usam alcance quando disponível e visualizações como "
                "alternativa. Taxas são descritivas, não demonstram causalidade nem "
                "atribuem usuários ativos a eventos do app sem instrumentação."
            ),
        }

    @staticmethod
    def breakdown(user_id, group_by):
        frame = AnalyticsService._frame(user_id)
        fields = {
            "campaign": ["campaign_id", "campaign_name"],
            "format": ["format"],
            "theme": ["theme"],
        }
        if group_by not in fields:
            raise ValueError("O parâmetro by deve ser campaign, format ou theme.")
        if frame.empty:
            return []
        grouping = fields[group_by]
        frame = frame.assign(
            _recorded=(frame["data_source"] == "recorded"),
            _unmeasured=(frame["data_source"] == "unmeasured"),
        )
        result = frame.groupby(grouping, dropna=False, as_index=False).agg(
            publications=("publication_id", "count"),
            simulated_publications=("is_simulated", "sum"),
            recorded_publications=("_recorded", "sum"),
            unmeasured_publications=("_unmeasured", "sum"),
            views=("views", "sum"),
            reach=("reach", "sum"),
            exposures=("exposures", "sum"),
            likes=("likes", "sum"),
            comments=("comments", "sum"),
            shares=("shares", "sum"),
            clicks=("clicks", "sum"),
            downloads=("downloads", "sum"),
            signups=("signups", "sum"),
            active_users=("active_users", "sum"),
        )
        def rate_series(numerators, denominators):
            return pd.Series(
                [
                    round(numerator / denominator, 4) if denominator else None
                    for numerator, denominator in zip(numerators, denominators)
                ],
                index=result.index,
                dtype=object,
            )

        result["download_rate"] = rate_series(
            result["downloads"], result["exposures"]
        )
        result["click_rate"] = rate_series(result["clicks"], result["exposures"])
        result["signup_rate"] = rate_series(result["signups"], result["downloads"])
        result["activation_rate"] = rate_series(
            result["active_users"], result["signups"]
        )
        result["active_user_rate"] = rate_series(
            result["active_users"], result["exposures"]
        )
        result["engagement_rate"] = rate_series(
            result["likes"] + result["comments"] + result["shares"],
            result["exposures"],
        )
        result["contains_simulated_data"] = result["simulated_publications"] > 0
        result["mixed_sources"] = (
            (result["simulated_publications"] > 0)
            & (result["recorded_publications"] > 0)
        )
        result["click_to_download_rate"] = rate_series(
            result["downloads"], result["clicks"]
        )
        return result.to_dict(orient="records")

    @staticmethod
    def recommendations(user_id):
        frame = AnalyticsService._frame(user_id)
        frame = frame[frame["data_source"] == "recorded"].copy()
        if frame.empty:
            return {
                "recommendations": [],
                "status": "insufficient_data",
                "source": "recorded_data_only",
            }

        recommendations = []
        for field, label in (("format", "formato"), ("theme", "tema")):
            grouped = frame.groupby(field, dropna=False).agg(
                publications=("publication_id", "count"),
                views=("views", "sum"),
                reach=("reach", "sum"),
                exposures=("exposures", "sum"),
                downloads=("downloads", "sum"),
            ).reset_index()
            grouped = grouped[grouped["publications"] >= 3]
            grouped = grouped[grouped["exposures"] > 0]
            if grouped.empty:
                continue
            grouped["download_rate"] = grouped["downloads"] / grouped["exposures"]
            best = grouped.sort_values("download_rate", ascending=False).iloc[0]
            recommendations.append({
                "type": f"best_{field}",
                "message": (
                    f"Na amostra registrada, {label} '{best[field]}' teve a maior taxa agregada "
                    f"de downloads por exposição ({best['download_rate']:.1%}), "
                    f"em {int(best['publications'])} publicações. Considere testar novas variações."
                ),
                "evidence": {
                    field: best[field],
                    "publications": int(best["publications"]),
                    "exposures": int(best["exposures"]),
                    "downloads": int(best["downloads"]),
                    "download_rate": round(float(best["download_rate"]), 4),
                },
            })
        return {
            "recommendations": recommendations,
            "status": "available" if recommendations else "insufficient_data",
            "source": "recorded_data_only",
            "note": (
                "Recomendações descritivas baseadas somente em dados registrados "
                "de campanhas não demonstrativas; associação não implica causalidade."
            ),
        }

    @staticmethod
    def assistant_context(user_id):
        from src.Application.Service.content_lab_service import ContentLabService

        breakdowns = {}
        for group_by in ("format", "theme"):
            groups = AnalyticsService.breakdown(user_id, group_by)
            groups.sort(key=lambda group: group["exposures"], reverse=True)
            breakdowns[group_by] = groups[:20]
        content = ContentLabService.performance(user_id)
        return {
            "dashboard": AnalyticsService.dashboard(user_id),
            "conversion_funnel": AnalyticsService.conversion_funnel(user_id),
            "breakdowns": breakdowns,
            "content_patterns": {
                "by_theme": content["by_theme"],
                "by_format": content["by_format"],
                "caption_terms": content["caption_patterns"],
                "note": content["note"],
            },
            "recommendations": AnalyticsService.recommendations(user_id),
            "note": (
                "Totais do dashboard combinam fontes demonstrativas, registradas e "
                "não medidas; consulte data_sources. Ativações não são atribuídas a "
                "eventos do app sem instrumentação específica."
            ),
        }

    @staticmethod
    def csv_text(user_id, filters=None):
        frame = AnalyticsService._frame(user_id, filters)
        if not frame.empty:
            frame["published_at"] = frame["published_at"].map(lambda value: value.isoformat())
        return frame.to_csv(index=False)


def db_query():
    from src.config.data_base import db

    return (
        db.session.query(Publication, Campaign, Metric, Conversion)
        .join(Campaign, Publication.campaign_id == Campaign.id)
        .outerjoin(Metric, Metric.publication_id == Publication.id)
        .outerjoin(Conversion, Conversion.publication_id == Publication.id)
    )