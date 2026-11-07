from src.config.data_base import db


class Conversion(db.Model):
    __tablename__ = "conversoes"
    __table_args__ = (
        db.CheckConstraint(
            "downloads >= 0 AND signups >= 0 AND active_users >= 0",
            name="ck_conversoes_nonnegative",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    publication_id = db.Column(
        db.Integer,
        db.ForeignKey("publicacoes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    downloads = db.Column(db.Integer, nullable=False, default=0)
    signups = db.Column(db.Integer, nullable=False, default=0)
    active_users = db.Column(db.Integer, nullable=False, default=0)
    registered_at = db.Column(
        db.DateTime, nullable=False, server_default=db.func.now(), onupdate=db.func.now()
    )
    publication = db.relationship("Publication", back_populates="conversion")

    def to_dict(self):
        return {
            "downloads": self.downloads,
            "signups": self.signups,
            "active_users": self.active_users,
            "registered_at": self.registered_at.isoformat() if self.registered_at else None,
        }