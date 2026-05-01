import logging
from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.database import CarrierEvent

logger = logging.getLogger(__name__)


class EventRepository:
    """Repository for carrier_events table operations."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, event_id: UUID) -> Optional[CarrierEvent]:
        """Fetch a carrier event by ID."""
        return self.db.query(CarrierEvent).filter(CarrierEvent.id == event_id).first()

    def update_status(
        self,
        event_id: UUID,
        status: str,
        classification: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        """Update the processing status of a carrier event."""
        update_data = {
            "status": status,
            "updated_at": datetime.utcnow(),
        }
        if classification is not None:
            update_data["classification"] = classification
        if error_message is not None:
            update_data["error_message"] = error_message

        self.db.query(CarrierEvent).filter(CarrierEvent.id == event_id).update(update_data)
        self.db.commit()

        logger.info(f"Event {event_id}: status → {status}, classification → {classification}")

    def increment_retry(self, event_id: UUID) -> None:
        """Increment the retry count for a carrier event."""
        self.db.query(CarrierEvent).filter(CarrierEvent.id == event_id).update(
            {"retry_count": CarrierEvent.retry_count + 1, "updated_at": datetime.utcnow()}
        )
        self.db.commit()
