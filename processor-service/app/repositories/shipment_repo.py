import logging
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.models.database import Shipment

logger = logging.getLogger(__name__)


class ShipmentRepository:
    """Repository for shipment-related database operations."""

    def __init__(self, db: Session):
        self.db = db

    def get_all(self, limit: int = 20, offset: int = 0) -> list[Shipment]:
        """Get all shipments with eager-loaded relationships and pagination."""
        return (
            self.db.query(Shipment)
            .options(
                joinedload(Shipment.carrier),
                joinedload(Shipment.origin_port),
                joinedload(Shipment.discharge_port),
                joinedload(Shipment.containers),
                joinedload(Shipment.docs),
                joinedload(Shipment.milestones),
            )
            .order_by(Shipment.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def count(self) -> int:
        """Get total count of shipments."""
        return self.db.query(Shipment).count()

    def get_by_id(self, shipment_id: UUID) -> Optional[Shipment]:
        """Get a shipment by ID with eager-loaded relationships."""
        return (
            self.db.query(Shipment)
            .options(
                joinedload(Shipment.carrier),
                joinedload(Shipment.origin_port),
                joinedload(Shipment.discharge_port),
                joinedload(Shipment.containers),
                joinedload(Shipment.docs),
                joinedload(Shipment.milestones),
            )
            .filter(Shipment.id == shipment_id)
            .first()
        )
