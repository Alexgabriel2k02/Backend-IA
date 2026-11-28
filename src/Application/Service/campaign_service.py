from datetime import date, datetime

from src.Infrastructure.Model.campaign import Campaign
from src.Infrastructure.Model.conversion import Conversion
from src.Infrastructure.Model.metric import Metric
from src.Infrastructure.Model.publication import Publication
from src.config.data_base import db


class CampaignService:
    @staticmethod
    def list_campaigns(user_id):
        return [
            campaign.to_dict()
            for campaign in Campaign.query.filter_by(created_by=user_id)
            .order_by(Campaign.created_at.desc())
            .all()
        ]

    @staticmethod
    def create_campaign(data, user_id):
        raw_name = data.get("name")
        if not isinstance(raw_name, str):
            return {"error": "invalid_input", "message": "O nome da campanha é obrigatório."}, 400
        name = raw_name.strip()
        if not name:
            return {"error": "invalid_input", "message": "O nome da campanha é obrigatório."}, 400
        status = data.get("status", "planned")
        if not isinstance(status, str) or status not in {"planned", "active", "completed", "paused"}:
            return {"error": "invalid_status", "message": "Status deve ser planned, active, completed ou paused."}, 400
        is_simulated = data.get("is_simulated", False)
        if not isinstance(is_simulated, bool):
            return {"error": "invalid_input", "message": "is_simulated deve ser booleano."}, 400
        if data.get("description") is not None and not isinstance(data["description"], str):
            return {"error": "invalid_input", "message": "A descrição deve ser texto."}, 400
        try:
            start_date = date.fromisoformat(data["start_date"]) if data.get("start_date") else None
            end_date = date.fromisoformat(data["end_date"]) if data.get("end_date") else None
        except ValueError:
            return {"error": "invalid_date", "message": "Use datas no formato AAAA-MM-DD."}, 400
        if start_date and end_date and end_date < start_date:
            return {"error": "invalid_date_range", "message": "A data final deve ser igual ou posterior à inicial."}, 400

        campaign = Campaign(
            name=name,
            description=data.get("description"),
            start_date=start_date,
            end_date=end_date,
            status=status,
            is_simulated=is_simulated,
            created_by=user_id,
        )
        db.session.add(campaign)
        db.session.commit()
        return campaign.to_dict(), 201

    @staticmethod
    def get_campaign(campaign_id, user_id):
        return Campaign.query.filter_by(id=campaign_id, created_by=user_id).first()

    @staticmethod
    def update_campaign(campaign_id, data, user_id):
        campaign = CampaignService.get_campaign(campaign_id, user_id)
        if not campaign:
            return {"error": "not_found", "message": "Campanha não encontrada."}, 404
        if "is_simulated" in data and not isinstance(data["is_simulated"], bool):
            return {"error": "invalid_input", "message": "is_simulated deve ser booleano."}, 400
        if "name" in data:
            raw_name = data.get("name")
            if not isinstance(raw_name, str):
                return {"error": "invalid_input", "message": "O nome da campanha deve ser texto."}, 400
            name = raw_name.strip()
            if not name:
                return {"error": "invalid_input", "message": "O nome da campanha não pode ser vazio."}, 400
            campaign.name = name
        if "description" in data:
            if data["description"] is not None and not isinstance(data["description"], str):
                return {"error": "invalid_input", "message": "A descrição deve ser texto."}, 400
            campaign.description = data["description"]
        if "status" in data:
            if not isinstance(data["status"], str) or data["status"] not in {"planned", "active", "completed", "paused"}:
                return {"error": "invalid_status", "message": "Status deve ser planned, active, completed ou paused."}, 400
            campaign.status = data["status"]
        if "is_simulated" in data:
            campaign.is_simulated = data["is_simulated"]
        try:
            if "start_date" in data:
                campaign.start_date = date.fromisoformat(data["start_date"]) if data["start_date"] else None
            if "end_date" in data:
                campaign.end_date = date.fromisoformat(data["end_date"]) if data["end_date"] else None
        except (TypeError, ValueError):
            return {"error": "invalid_date", "message": "Use datas no formato AAAA-MM-DD."}, 400
        if campaign.start_date and campaign.end_date and campaign.end_date < campaign.start_date:
            return {"error": "invalid_date_range", "message": "A data final deve ser igual ou posterior à inicial."}, 400
        db.session.commit()
        return campaign.to_dict(), 200

    @staticmethod
    def delete_campaign(campaign_id, user_id):
        campaign = CampaignService.get_campaign(campaign_id, user_id)
        if not campaign:
            return {"error": "not_found", "message": "Campanha não encontrada."}, 404
        db.session.delete(campaign)
        db.session.commit()
        return {"message": "Campanha removida."}, 200

    @staticmethod
    def list_publications(campaign_id, user_id):
        campaign = CampaignService.get_campaign(campaign_id, user_id)
        if not campaign:
            return None
        return [publication.to_dict() for publication in campaign.publications]

    @staticmethod
    def create_publication(campaign_id, data, user_id):
        campaign = CampaignService.get_campaign(campaign_id, user_id)
        if not campaign:
            return {"error": "not_found", "message": "Campanha não encontrada."}, 404
        title = data.get("title")
        theme = data.get("theme")
        content_format = data.get("format")
        if not all(isinstance(value, str) for value in (title, theme, content_format)):
            return {"error": "invalid_input", "message": "Título, tema e formato devem ser texto."}, 400
        title = title.strip()
        theme = theme.strip()
        content_format = content_format.strip().lower()
        if not title or not theme or content_format not in {"reels", "carousel", "image"}:
            return {"error": "invalid_input", "message": "Informe título, tema e formato reels, carousel ou image."}, 400
        if any(
            data.get(field) is not None and not isinstance(data[field], str)
            for field in ("caption", "link", "instagram_media_id")
        ):
            return {"error": "invalid_input", "message": "Legenda, link e ID do Instagram devem ser texto."}, 400
        instagram_media_id = data.get("instagram_media_id")
        if instagram_media_id and len(instagram_media_id.strip()) > 100:
            return {"error": "invalid_input", "message": "O ID de mídia do Instagram deve ter até 100 caracteres."}, 400
        try:
            published_at = datetime.fromisoformat(data["published_at"])
        except (KeyError, TypeError, ValueError):
            return {"error": "invalid_date", "message": "Informe published_at em formato ISO 8601."}, 400

        publication = Publication(
            campaign_id=campaign.id,
            title=title,
            theme=theme,
            format=content_format,
            caption=data.get("caption"),
            instagram_media_id=instagram_media_id.strip() if instagram_media_id else None,
            published_at=published_at,
            link=data.get("link"),
        )
        db.session.add(publication)
        db.session.commit()
        return publication.to_dict(), 201

    @staticmethod
    def update_publication_data(publication_id, data, user_id):
        publication = Publication.query.join(Campaign).filter(
            Publication.id == publication_id, Campaign.created_by == user_id
        ).first()
        if not publication:
            return {"error": "not_found", "message": "Publicação não encontrada."}, 404
        for field in ("title", "theme", "caption", "link", "instagram_media_id"):
            if field in data:
                value = data[field]
                if value is not None and not isinstance(value, str):
                    return {"error": "invalid_input", "message": f"O campo {field} deve ser texto."}, 400
                if field in {"title", "theme"} and not (value or "").strip():
                    return {"error": "invalid_input", "message": f"O campo {field} não pode ser vazio."}, 400
                if field == "instagram_media_id" and value and len(value.strip()) > 100:
                    return {"error": "invalid_input", "message": "O ID de mídia do Instagram deve ter até 100 caracteres."}, 400
                setattr(publication, field, value.strip() if isinstance(value, str) else value)
        if "format" in data:
            raw_format = data.get("format")
            if not isinstance(raw_format, str):
                return {"error": "invalid_input", "message": "Formato deve ser texto."}, 400
            content_format = raw_format.strip().lower()
            if content_format not in {"reels", "carousel", "image"}:
                return {"error": "invalid_input", "message": "Formato deve ser reels, carousel ou image."}, 400
            publication.format = content_format
        if "published_at" in data:
            try:
                publication.published_at = datetime.fromisoformat(data["published_at"])
            except (TypeError, ValueError):
                return {"error": "invalid_date", "message": "Informe published_at em formato ISO 8601."}, 400
        db.session.commit()
        return publication.to_dict(), 200

    @staticmethod
    def delete_publication(publication_id, user_id):
        publication = Publication.query.join(Campaign).filter(
            Publication.id == publication_id, Campaign.created_by == user_id
        ).first()
        if not publication:
            return {"error": "not_found", "message": "Publicação não encontrada."}, 404
        db.session.delete(publication)
        db.session.commit()
        return {"message": "Publicação removida."}, 200

    @staticmethod
    def save_counts(model, publication_id, data, user_id, fields):
        publication = Publication.query.join(Campaign).filter(
            Publication.id == publication_id, Campaign.created_by == user_id
        ).first()
        if not publication:
            return {"error": "not_found", "message": "Publicação não encontrada."}, 404
        values = {}
        for field in fields:
            if field in data:
                value = data[field]
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    return {"error": "invalid_count", "message": f"{field} deve ser um inteiro não negativo."}, 400
                values[field] = value
        if not values:
            return {"error": "invalid_input", "message": "Informe ao menos uma métrica para atualizar."}, 400
        record = model.query.filter_by(publication_id=publication.id).first()
        if not record:
            record = model(publication_id=publication.id)
            db.session.add(record)
        for field, value in values.items():
            setattr(record, field, value)
        if "reach" in values:
            record.reach_available = True
        db.session.commit()
        return record.to_dict(), 200