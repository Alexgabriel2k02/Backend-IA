from src.config.data_base import db


class CaptionExperiment(db.Model):
    __tablename__ = "caption_experiments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False,
        index=True,
    )
    title = db.Column(db.String(120), nullable=False)
    theme = db.Column(db.String(100), nullable=False)
    format = db.Column(db.String(30), nullable=False)
    journey_stage = db.Column(db.String(30), nullable=False)
    is_simulated = db.Column(db.Boolean, nullable=False, default=True)
    results_recorded = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    variants = db.relationship(
        "CaptionVariant",
        back_populates="experiment",
        cascade="all, delete-orphan",
        order_by="CaptionVariant.variant_key",
    )

    def to_dict(self):
        variants = [variant.to_dict() for variant in self.variants]
        measured = [
            variant for variant in variants
            if variant["active_user_rate"] is not None
        ]
        complete = len(variants) == 2 and self.results_recorded
        has_results = self.results_recorded
        leader = (
            max(measured, key=lambda variant: variant["active_user_rate"])
            if complete and measured else None
        )
        return {
            "id": self.id,
            "title": self.title,
            "theme": self.theme,
            "format": self.format,
            "journey_stage": self.journey_stage,
            "is_simulated": self.is_simulated,
            "results_recorded": self.results_recorded,
            "status": (
                "simulated" if self.is_simulated and has_results
                else "measured" if complete and not self.is_simulated
                else "incomplete" if has_results
                else "planned"
            ),
            "measurement_source": (
                "simulated" if self.is_simulated and has_results
                else "manual" if has_results and not self.is_simulated
                else None
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "variants": variants,
            "leader": leader["variant_key"] if leader else None,
            "leader_metric": "active_user_rate",
            "note": (
                "Resultados registrados manualmente; o experimento não distribui "
                "audiência nem publica variantes automaticamente."
            ),
        }


class CaptionVariant(db.Model):
    __tablename__ = "caption_variants"
    __table_args__ = (
        db.UniqueConstraint("experiment_id", "variant_key"),
        db.CheckConstraint(
            "impressions >= clicks AND clicks >= downloads "
            "AND downloads >= signups AND signups >= active_users "
            "AND active_users >= 0",
            name="ck_caption_variants_funnel_counts",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    experiment_id = db.Column(
        db.Integer,
        db.ForeignKey("caption_experiments.id", ondelete="CASCADE"),
        nullable=False,
    )
    variant_key = db.Column(db.String(1), nullable=False)
    caption = db.Column(db.Text, nullable=False)
    impressions = db.Column(db.Integer, nullable=False, default=0)
    clicks = db.Column(db.Integer, nullable=False, default=0)
    downloads = db.Column(db.Integer, nullable=False, default=0)
    signups = db.Column(db.Integer, nullable=False, default=0)
    active_users = db.Column(db.Integer, nullable=False, default=0)
    experiment = db.relationship("CaptionExperiment", back_populates="variants")

    @staticmethod
    def _rate(numerator, denominator):
        return round(numerator / denominator, 4) if denominator else None

    def to_dict(self):
        return {
            "variant_key": self.variant_key,
            "caption": self.caption,
            "impressions": self.impressions,
            "clicks": self.clicks,
            "downloads": self.downloads,
            "signups": self.signups,
            "active_users": self.active_users,
            "click_rate": self._rate(self.clicks, self.impressions),
            "download_rate": self._rate(self.downloads, self.clicks),
            "signup_rate": self._rate(self.signups, self.downloads),
            "activation_rate": self._rate(self.active_users, self.signups),
            "active_user_rate": self._rate(self.active_users, self.impressions),
        }
