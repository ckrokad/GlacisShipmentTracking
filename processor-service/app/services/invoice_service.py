import logging
import uuid
import uuid_utils
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.database import (
    Carrier,
    Invoice,
    InvoiceLineItem,
    InvoiceMilestone,
)
from app.models.schemas import NormalizedInvoice
from app.services.state_machine import can_transition_invoice

logger = logging.getLogger(__name__)


class InvoiceService:
    """Handles invoice entity matching, creation, and state transitions."""

    def __init__(self, db: Session):
        self.db = db

    def process_invoice(
        self, normalized: NormalizedInvoice, raw_event_id: uuid.UUID
    ) -> Invoice:
        """
        Process a normalized invoice event:
        1. Find or create carrier
        2. Match existing invoice by vendor_doc_ref
        3. Create or update invoice
        4. Apply state machine
        5. Record milestone

        Returns:
            The created or updated Invoice
        """
        # Step 1: Find or create carrier
        carrier = self._find_or_create_carrier(normalized.carrier_name)

        # Step 2: Entity matching by vendor_doc_ref
        invoice = (
            self.db.query(Invoice)
            .filter(Invoice.vendor_doc_ref == normalized.vendor_doc_ref)
            .first()
        )

        if invoice:
            logger.info(f"Matched existing invoice: {invoice.id}")
            # Step 3: Apply state machine
            if can_transition_invoice(invoice.current_status, normalized.canonical_status):
                invoice.current_status = normalized.canonical_status
                invoice.updated_at = datetime.utcnow()

            # Update fields that may come from later events
            if normalized.remitter and not invoice.remitter:
                invoice.remitter = normalized.remitter
            if normalized.memo and not invoice.memo:
                invoice.memo = normalized.memo
            if normalized.total_amount and not invoice.total_amount:
                invoice.total_amount = Decimal(str(normalized.total_amount))
            if normalized.currency and not invoice.currency:
                invoice.currency = normalized.currency
            if normalized.due_at and not invoice.due_at:
                invoice.due_at = self._parse_timestamp(normalized.due_at)
            
            # If line items were missing (e.g. from a PAID event that arrived first), add them now
            if normalized.line_items and not invoice.line_items:
                for item in normalized.line_items:
                    line_item = InvoiceLineItem(
                        invoice_id=invoice.id,
                        description=item.description,
                        amount=Decimal(str(item.amount)),
                        currency=item.currency or invoice.currency or normalized.currency,
                    )
                    self.db.add(line_item)
        else:
            # Step 3b: Create new invoice
            logger.info(f"Creating new invoice: {normalized.vendor_doc_ref}")
            invoice = Invoice(
                id=uuid.UUID(str(uuid_utils.uuid7())),
                vendor_doc_ref=normalized.vendor_doc_ref,
                carrier_id=carrier.id if carrier else None,
                linked_bl=normalized.linked_bl,
                current_status=normalized.canonical_status,
                currency=normalized.currency,
                total_amount=Decimal(str(normalized.total_amount)) if normalized.total_amount else None,
                remitter=normalized.remitter,
                due_at=self._parse_timestamp(normalized.due_at) if normalized.due_at else None,
                memo=normalized.memo,
            )
            self.db.add(invoice)
            self.db.flush()

            # Add line items
            for item in normalized.line_items:
                line_item = InvoiceLineItem(
                    invoice_id=invoice.id,
                    description=item.description,
                    amount=Decimal(str(item.amount)),
                    currency=item.currency or normalized.currency,
                )
                self.db.add(line_item)

        # Step 4: Always record the milestone
        milestone_ts = self._parse_timestamp(normalized.milestone_timestamp)
        milestone = InvoiceMilestone(
            invoice_id=invoice.id,
            raw_event_id=raw_event_id,
            canonical_status=normalized.canonical_status,
            external_status=normalized.external_status,
            milestone_timestamp=milestone_ts,
        )
        self.db.add(milestone)

        self.db.commit()
        logger.info(
            f"Invoice {invoice.id}: milestone recorded "
            f"(status={normalized.canonical_status}, "
            f"current_status={invoice.current_status})"
        )
        return invoice

    def _find_or_create_carrier(self, name: Optional[str]) -> Optional[Carrier]:
        """Find carrier by name, create if not found."""
        if not name:
            return None

        carrier = self.db.query(Carrier).filter(Carrier.name == name).first()
        if not carrier:
            carrier = Carrier(name=name)
            self.db.add(carrier)
            self.db.flush()

        return carrier

    def _parse_timestamp(self, ts_string: str) -> datetime:
        """Parse various timestamp formats."""
        from dateutil import parser
        try:
            return parser.parse(ts_string)
        except (ValueError, TypeError):
            logger.warning(f"Failed to parse timestamp: {ts_string}, using now()")
            return datetime.utcnow()
