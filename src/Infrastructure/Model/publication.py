from src.config.data_base import db


class Publication(db.Model):
    __tablename__ = "publicacoes"

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(
        db.Integer, db.ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False
    )
    title = db.Column(db.String(200), nullable=False)
    theme = db.Column(db.String(100), nullable=False)
    format = db.Column(db.String(30), nullable=False)
    caption = db.Column(db.Text)
    instagram_media_id = db.Column(db.String(100))
    published_at = db.Column(db.DateTime, nullable=False, index=True)
    link = db.Column(db.String(500))
    campaign = db.relationship("Campaign", back_populates="publications")
    metric = db.relationship(
        "Metric", back_populates="publication", cascade="all, delete-orphan", uselist=False
    )
    conversion = db.relationship(
        "Conversion", back_populates="publication", cascade="all, delete-orphan", uselist=False
    )

    def to_dict(self):
        metric = self.metric
        conversion = self.conversion
        return {
            "id": self.id,
            "campaign_id": self.campaign_id,
            "campaign_name": self.campaign.name if self.campaign else None,
            "is_simulated": self.campaign.is_simulated if self.campaign else False,
            "data_source": (
                "simulated" if self.campaign and self.campaign.is_simulated
                else "recorded" if metric or conversion
                else "unmeasured"
            ),
            "title": self.title,
            "theme": self.theme,
            "format": self.format,
            "caption": self.caption,
            "instagram_media_id": self.instagram_media_id,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "link": self.link,
            "metrics": metric.to_dict() if metric else None,
            "conversions": conversion.to_dict() if conversion else None,
        }