import logging
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.models.database import Invoice

logger = logging.getLogger(__name__)


class InvoiceRepository:
    """Repository for invoice-related database operations."""

    def __init__(self, db: Session):
        self.db = db

    def get_all(self, limit: int = 20, offset: int = 0) -> list[Invoice]:
        """Get all invoices with eager-loaded relationships and pagination."""
        return (
            self.db.query(Invoice)
            .options(
                joinedload(Invoice.carrier),
                joinedload(Invoice.line_items),
                joinedload(Invoice.milestones),
            )
            .order_by(Invoice.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def count(self) -> int:
        """Get total count of invoices."""
        return self.db.query(Invoice).count()

    def get_by_id(self, invoice_id: UUID) -> Optional[Invoice]:
        """Get an invoice by ID with eager-loaded relationships."""
        return (
            self.db.query(Invoice)
            .options(
                joinedload(Invoice.carrier),
                joinedload(Invoice.line_items),
                joinedload(Invoice.milestones),
            )
            .filter(Invoice.id == invoice_id)
            .first()
        )
