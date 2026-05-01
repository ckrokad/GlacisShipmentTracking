import asyncio
import json
import logging
from uuid import UUID

from app.llm.classifier import Classifier
from app.llm.normalizer import Normalizer
from app.models.database import SessionLocal, UnclassifiedEvent
from app.repositories.event_repo import EventRepository
from app.services.shipment_service import ShipmentService
from app.services.invoice_service import InvoiceService

logger = logging.getLogger(__name__)


class EventProcessor:
    """
    Orchestrates the full processing pipeline:
    1. Fetch raw event from DB
    2. LLM Call 1: Classify (shipment / invoice / unclassified)
    3. LLM Call 2: Normalize (extract structured fields)
    4. Entity matching + state machine + persist
    """

    def __init__(self):
        self.classifier = Classifier()
        self.normalizer = Normalizer()

    async def process_event(self, event_id: str) -> None:
        """
        Process a single carrier event through the full pipeline.

        Args:
            event_id: UUID string of the carrier_events record
        """
        db = SessionLocal()
        event_repo = EventRepository(db)

        try:
            event_uuid = UUID(event_id)

            # Step 1: Fetch raw event
            event = event_repo.get_by_id(event_uuid)
            if not event:
                logger.error(f"Event {event_id} not found in database")
                return

            # Mark as processing
            event_repo.update_status(event_uuid, "processing")

            # Parse the raw payload
            payload = event.event_data
            if isinstance(payload, str):
                payload = json.loads(payload)

            # Step 2: Classify
            logger.info(f"Classifying event {event_id}...")
            classification = await self.classifier.classify(payload)

            # Update classification on the event
            event_repo.update_status(
                event_uuid, "processing", classification=classification.event_type
            )

            # Step 3: Route based on classification
            if classification.event_type == "unclassified":
                await self._handle_unclassified(db, event_uuid, payload, classification)
                event_repo.update_status(event_uuid, "success", classification="unclassified")
                return

            if classification.event_type == "shipment":
                await self._handle_shipment(db, event_uuid, payload)
            elif classification.event_type == "invoice":
                await self._handle_invoice(db, event_uuid, payload)

            # Mark as success
            event_repo.update_status(
                event_uuid, "success", classification=classification.event_type
            )
            logger.info(f"Event {event_id} processed successfully as {classification.event_type}")

        except Exception as e:
            logger.error(f"Failed to process event {event_id}: {e}", exc_info=True)
            try:
                event_repo.increment_retry(UUID(event_id))
                event_repo.update_status(
                    UUID(event_id), "failed", error_message=str(e)[:500]
                )
            except Exception as update_err:
                logger.error(f"Failed to update event status: {update_err}")
            raise  # Re-raise for the consumer to handle DLQ

        finally:
            db.close()

    async def _handle_shipment(
        self, db, event_uuid: UUID, payload: dict
    ) -> None:
        """Normalize and persist a shipment event."""
        logger.info(f"Normalizing shipment for event {event_uuid}...")
        normalized = await self.normalizer.normalize_shipment(payload)

        shipment_service = ShipmentService(db)
        shipment_service.process_shipment(normalized, event_uuid)

    async def _handle_invoice(
        self, db, event_uuid: UUID, payload: dict
    ) -> None:
        """Normalize and persist an invoice event."""
        logger.info(f"Normalizing invoice for event {event_uuid}...")
        normalized = await self.normalizer.normalize_invoice(payload)

        invoice_service = InvoiceService(db)
        invoice_service.process_invoice(normalized, event_uuid)

    async def _handle_unclassified(
        self, db, event_uuid: UUID, payload: dict, classification
    ) -> None:
        """Store an unclassified event."""
        logger.info(f"Event {event_uuid} classified as unclassified")
        unclassified = UnclassifiedEvent(
            raw_event_id=event_uuid,
            event_data=payload,
            reason=f"LLM classified as unclassified (confidence: {classification.confidence:.2f})",
        )
        db.add(unclassified)
        db.commit()
