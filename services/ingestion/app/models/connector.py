from sqlalchemy import Column, String, JSON, DateTime
from sqlalchemy.orm import relationship

from shared.models.base import TenantAwareBase


class Connector(TenantAwareBase):
    __tablename__ = "connectors"

    type = Column(String(64), nullable=False)
    config_json = Column(JSON, nullable=True)
    name = Column(String(256), nullable=False)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(32), nullable=False, default="active")

    ingestion_jobs = relationship(
        "IngestionJob",
        back_populates="connector",
        foreign_keys="IngestionJob.connector_id",
    )

    def __repr__(self) -> str:
        return f"<Connector id={self.id} type={self.type} status={self.status}>"
