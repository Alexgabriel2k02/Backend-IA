import json
import math
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from flask import current_app

from src.Infrastructure.Model import Campaign, Metric, Publication
from src.config.data_base import db


class InstagramInsightsError(Exception):
    def __init__(self, error, message, status_code):
        super().__init__(message)
        self.error = error
        self.status_code = status_code


class InstagramInsightsService:
    @staticmethod
    def sync_publication(publication_id, user_id):
        publication = (
            Publication.query.join(Campaign)
            .filter(
                Publication.id == publication_id,
                Campaign.created_by == user_id,
            )
            .first()
        )
        if not publication:
            raise InstagramInsightsError(
                "not_found", "Publicação não encontrada.", 404
            )
        if publication.campaign.is_simulated:
            raise InstagramInsightsError(
                "simulated_publication",
                "Sincronize apenas publicações de campanhas com dados reais.",
                400,
            )
        if not publication.instagram_media_id:
            raise InstagramInsightsError(
                "missing_media_id",
                "Informe o ID de mídia do Instagram na publicação.",
                400,
            )

        access_token = current_app.config.get("INSTAGRAM_ACCESS_TOKEN")
        if not access_token:
            raise InstagramInsightsError(
                "instagram_not_configured",
                "Configure INSTAGRAM_ACCESS_TOKEN no backend para sincronizar métricas.",
                503,
            )
        version = current_app.config.get("INSTAGRAM_GRAPH_VERSION", "v27.0")
        if not re.fullmatch(r"v\d+\.\d+", version):
            raise InstagramInsightsError(
                "instagram_invalid_configuration",
                "INSTAGRAM_GRAPH_VERSION deve seguir o formato vNN.N.",
                500,
            )

        media_id = publication.instagram_media_id.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", media_id):
            raise InstagramInsightsError(
                "invalid_media_id", "O ID de mídia do Instagram é inválido.", 400
            )

        insights = InstagramInsightsService._graph_get(
            version, f"{media_id}/insights", access_token,
            {"metric": "reach,views,likes,comments,shares"},
        )
        values = {
            field: InstagramInsightsService._metric_value(insights, field)
            for field in ("reach", "views", "likes", "comments", "shares")
        }
        updated_fields = [
            field for field, value in values.items() if value is not None
        ]
        if not updated_fields:
            raise InstagramInsightsError(
                "instagram_insights_unavailable",
                "O Instagram não retornou métricas para esta mídia; confira se ela está elegível e tente novamente mais tarde.",
                502,
            )
        record = Metric.query.filter_by(publication_id=publication.id).first()
        if not record:
            record = Metric(publication_id=publication.id)
            db.session.add(record)
        for field, value in values.items():
            if value is not None:
                setattr(record, field, value)
        if values["reach"] is not None:
            record.reach_available = True
        db.session.commit()
        return {
            "publication_id": publication.id,
            "metrics": record.to_dict(),
            "updated_fields": updated_fields,
            "source": "instagram_graph_api",
            "note": (
                "Métricas sincronizadas: " + ", ".join(updated_fields) + ". A API do Instagram não "
                "fornece cliques no link, instalações, cadastros ou usuários ativos por post."
            ),
        }

    @staticmethod
    def _graph_get(version, path, access_token, params):
        url = (
            f"https://graph.facebook.com/{version}/{quote(path, safe='/')}"
            f"?{urlencode(params)}"
        )
        request = Request(
            url,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
        )
        try:
            with urlopen(request, timeout=15) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            try:
                details = json.loads(error.read().decode("utf-8"))
                provider_error = details.get("error", {})
                provider_code = provider_error.get("code")
            except (AttributeError, UnicodeDecodeError, json.JSONDecodeError):
                provider_code = None
            if error.code == 401 or str(provider_code) == "190":
                raise InstagramInsightsError(
                    "instagram_invalid_token",
                    "O Instagram recusou o token configurado. Atualize as credenciais no backend.",
                    502,
                ) from error
            raise InstagramInsightsError(
                "instagram_provider_error",
                "O Instagram não autorizou a leitura. Confira o token, as permissões e o ID da mídia.",
                502,
            ) from error
        except (URLError, TimeoutError, OSError) as error:
            raise InstagramInsightsError(
                "instagram_unavailable",
                "Não foi possível conectar à API do Instagram.",
                503,
            ) from error
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise InstagramInsightsError(
                "instagram_invalid_response",
                "A API do Instagram retornou uma resposta inválida.",
                502,
            ) from error
        if not isinstance(result, dict):
            raise InstagramInsightsError(
                "instagram_provider_error",
                "A API do Instagram retornou um erro. Confira as permissões e o ID da mídia.",
                502,
            )
        provider_error = result.get("error")
        if provider_error:
            if (
                isinstance(provider_error, dict)
                and str(provider_error.get("code")) == "190"
            ):
                raise InstagramInsightsError(
                    "instagram_invalid_token",
                    "O Instagram recusou o token configurado. Atualize as credenciais no backend.",
                    502,
                )
            raise InstagramInsightsError(
                "instagram_provider_error",
                "A API do Instagram retornou um erro. Confira as permissões e o ID da mídia.",
                502,
            )
        return result

    @staticmethod
    def _metric_value(response, name):
        entries = response.get("data")
        if not isinstance(entries, list):
            return None
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("name") != name:
                continue
            values = entry.get("values")
            value = (
                values[-1].get("value")
                if isinstance(values, list) and values
                and isinstance(values[-1], dict)
                else entry.get("value")
            )
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if math.isfinite(value) and value >= 0 and float(value).is_integer():
                    return int(value)
            total = entry.get("total_value")
            value = total.get("value") if isinstance(total, dict) else None
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if math.isfinite(value) and value >= 0 and float(value).is_integer():
                    return int(value)
        return None
