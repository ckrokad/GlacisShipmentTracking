import logging
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.database import UnclassifiedEvent

logger = logging.getLogger(__name__)


class UnclassifiedRepository:
    """Repository for unclassified event operations."""

    def __init__(self, db: Session):
        self.db = db

    def get_all(self, limit: int = 20, offset: int = 0) -> list[UnclassifiedEvent]:
        """Get all unclassified events with pagination."""
        return (
            self.db.query(UnclassifiedEvent)
            .order_by(UnclassifiedEvent.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def count(self) -> int:
        """Get total count of unclassified events."""
        return self.db.query(UnclassifiedEvent).count()

    def get_by_id(self, event_id: int) -> Optional[UnclassifiedEvent]:
        """Get an unclassified event by ID."""
        return (
            self.db.query(UnclassifiedEvent)
            .filter(UnclassifiedEvent.id == event_id)
            .first()
        )
