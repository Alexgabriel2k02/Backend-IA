from datetime import date, datetime, time, timedelta

import pandas as pd

from src.Infrastructure.Model.campaign import Campaign
from src.Infrastructure.Model.conversion import Conversion
from src.Infrastructure.Model.metric import Metric
from src.Infrastructure.Model.publication import Publication


class AnalyticsService:
    COLUMNS = [
        "publication_id", "campaign_id", "campaign_name", "is_simulated", "title",
        "theme", "format", "published_at", "views", "likes", "comments", "shares",
        "clicks", "downloads", "signups", "active_users",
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
                "title": publication.title,
                "theme": publication.theme,
                "format": publication.format,
                "published_at": publication.published_at,
                "views": metric.views if metric else 0,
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
        totals = {
            "publications": int(len(frame)),
            "views": int(frame["views"].sum()),
            "likes": int(frame["likes"].sum()),
            "comments": int(frame["comments"].sum()),
            "shares": int(frame["shares"].sum()),
            "clicks": int(frame["clicks"].sum()),
            "downloads": int(frame["downloads"].sum()),
            "signups": int(frame["signups"].sum()),
            "active_users": int(frame["active_users"].sum()),
            "campaigns": int(Campaign.query.filter_by(created_by=user_id).count()),
        }
        if frame.empty:
            return {"totals": totals, "monthly": []}
        frame["month"] = pd.to_datetime(frame["published_at"]).dt.to_period("M").astype(str)
        monthly = frame.groupby("month", as_index=False)[
            ["views", "likes", "shares", "clicks", "downloads", "signups", "active_users"]
        ].sum()
        return {"totals": totals, "monthly": monthly.to_dict(orient="records")}

    @staticmethod
    def conversion_funnel(user_id):
        frame = AnalyticsService._frame(user_id)
        views = int(frame["views"].sum())
        clicks = int(frame["clicks"].sum())
        downloads = int(frame["downloads"].sum())
        signups = int(frame["signups"].sum())
        active_users = int(frame["active_users"].sum())

        def rate(current, previous):
            return round(current / previous, 4) if previous else None

        return {
            "stages": [
                {"name": "views", "count": views, "conversion_from_previous": None},
                {"name": "clicks", "count": clicks, "conversion_from_previous": rate(clicks, views)},
                {"name": "downloads", "count": downloads, "conversion_from_previous": rate(downloads, clicks)},
                {"name": "signups", "count": signups, "conversion_from_previous": rate(signups, downloads)},
                {"name": "active_users", "count": active_users, "conversion_from_previous": rate(active_users, signups)},
            ],
            "note": "Taxas descritivas sobre os totais registrados; não demonstram causalidade nem atribuição individual.",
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
        result = frame.groupby(grouping, dropna=False, as_index=False).agg(
            publications=("publication_id", "count"),
            views=("views", "sum"),
            likes=("likes", "sum"),
            comments=("comments", "sum"),
            shares=("shares", "sum"),
            clicks=("clicks", "sum"),
            downloads=("downloads", "sum"),
            signups=("signups", "sum"),
            active_users=("active_users", "sum"),
        )
        result["download_rate"] = result.apply(
            lambda row: round(row["downloads"] / row["views"], 4) if row["views"] else None,
            axis=1,
        )
        result["engagement_rate"] = result.apply(
            lambda row: round((row["likes"] + row["comments"] + row["shares"]) / row["views"], 4)
            if row["views"] else None,
            axis=1,
        )
        return result.to_dict(orient="records")

    @staticmethod
    def recommendations(user_id):
        frame = AnalyticsService._frame(user_id)
        if frame.empty:
            return {"recommendations": [], "status": "insufficient_data"}

        frame = frame.copy()
        frame["download_rate"] = frame.apply(
            lambda row: row["downloads"] / row["views"] if row["views"] else 0,
            axis=1,
        )
        recommendations = []
        for field, label in (("format", "formato"), ("theme", "tema")):
            grouped = frame.groupby(field, dropna=False).agg(
                publications=("publication_id", "count"),
                views=("views", "sum"),
                downloads=("downloads", "sum"),
            ).reset_index()
            grouped = grouped[grouped["publications"] >= 3]
            grouped = grouped[grouped["views"] > 0]
            if grouped.empty:
                continue
            grouped["download_rate"] = grouped["downloads"] / grouped["views"]
            best = grouped.sort_values("download_rate", ascending=False).iloc[0]
            recommendations.append({
                "type": f"best_{field}",
                "message": (
                    f"Na amostra registrada, {label} '{best[field]}' teve a maior taxa agregada "
                    f"de downloads por visualização ({best['download_rate']:.1%}), "
                    f"em {int(best['publications'])} publicações. Considere testar novas variações."
                ),
                "evidence": {
                    field: best[field],
                    "publications": int(best["publications"]),
                    "views": int(best["views"]),
                    "downloads": int(best["downloads"]),
                    "download_rate": round(float(best["download_rate"]), 4),
                },
            })
        return {
            "recommendations": recommendations,
            "status": "available" if recommendations else "insufficient_data",
            "note": "Recomendações descritivas baseadas nos dados registrados; associação não implica causalidade.",
        }

    @staticmethod
    def assistant_context(user_id):
        breakdowns = {}
        for group_by in ("campaign", "format", "theme"):
            groups = AnalyticsService.breakdown(user_id, group_by)
            groups.sort(key=lambda group: group["views"], reverse=True)
            breakdowns[group_by] = {
                "group_count": len(groups),
                "top_groups": groups[:20],
            }
        return {
            "dashboard": AnalyticsService.dashboard(user_id),
            "conversion_funnel": AnalyticsService.conversion_funnel(user_id),
            "breakdowns": breakdowns,
            "recommendations": AnalyticsService.recommendations(user_id),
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