from src.config.data_base import db


class Metric(db.Model):
    __tablename__ = "metricas"
    __table_args__ = (
        db.CheckConstraint(
            "views >= 0 AND reach >= 0 AND likes >= 0 AND comments >= 0 "
            "AND shares >= 0 AND clicks >= 0",
            name="ck_metricas_nonnegative",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    publication_id = db.Column(
        db.Integer,
        db.ForeignKey("publicacoes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    views = db.Column(db.Integer, nullable=False, default=0)
    reach = db.Column(db.Integer, nullable=False, default=0)
    reach_available = db.Column(db.Boolean, nullable=False, default=False)
    likes = db.Column(db.Integer, nullable=False, default=0)
    comments = db.Column(db.Integer, nullable=False, default=0)
    shares = db.Column(db.Integer, nullable=False, default=0)
    clicks = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(
        db.DateTime, nullable=False, server_default=db.func.now(), onupdate=db.func.now()
    )
    publication = db.relationship("Publication", back_populates="metric")

    def to_dict(self):
        return {
            "views": self.views,
            "reach": self.reach,
            "reach_available": self.reach_available,
            "likes": self.likes,
            "comments": self.comments,
            "shares": self.shares,
            "clicks": self.clicks,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }