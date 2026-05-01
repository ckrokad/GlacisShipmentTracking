import json
import logging

from pydantic import ValidationError

from app.llm.client import OllamaClient, load_prompt
from app.models.schemas import NormalizedShipment, NormalizedInvoice

logger = logging.getLogger(__name__)


class Normalizer:
    """Normalizes webhook payloads into structured domain schemas."""

    def __init__(self):
        self.client = OllamaClient()
        self.shipment_prompt = load_prompt("normalize_shipment.txt")
        self.invoice_prompt = load_prompt("normalize_invoice.txt")

    async def normalize_shipment(self, payload: dict) -> NormalizedShipment:
        """
        Normalize a shipment webhook payload using the LLM.

        Args:
            payload: The raw webhook JSON payload

        Returns:
            NormalizedShipment with extracted and canonical fields

        Raises:
            ValueError: If normalization fails after retries
        """
        prompt = self.shipment_prompt.replace("{payload}", json.dumps(payload, indent=2))
        raw_result = await self.client.generate(prompt)

        try:
            result = NormalizedShipment(**raw_result)
        except ValidationError as e:
            logger.error(f"Shipment normalization validation failed: {e}")
            raise ValueError(f"Invalid shipment normalization: {e}")

        # Validate canonical status
        valid_statuses = {"PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"}
        if result.canonical_status not in valid_statuses:
            logger.warning(
                f"LLM returned invalid shipment status: {result.canonical_status}"
            )
            raise ValueError(f"Invalid canonical status: {result.canonical_status}")

        logger.info(
            f"Normalized shipment: status={result.canonical_status}, "
            f"doc={result.doc_type}:{result.doc_number}, "
            f"container={result.container_number}"
        )
        return result

    async def normalize_invoice(self, payload: dict) -> NormalizedInvoice:
        """
        Normalize an invoice webhook payload using the LLM.

        Args:
            payload: The raw webhook JSON payload

        Returns:
            NormalizedInvoice with extracted and canonical fields

        Raises:
            ValueError: If normalization fails after retries
        """
        prompt = self.invoice_prompt.replace("{payload}", json.dumps(payload, indent=2))
        raw_result = await self.client.generate(prompt)

        try:
            result = NormalizedInvoice(**raw_result)
        except ValidationError as e:
            logger.error(f"Invoice normalization validation failed: {e}")
            raise ValueError(f"Invalid invoice normalization: {e}")

        # Validate canonical status
        valid_statuses = {"ISSUED", "PAID", "VOIDED", "REFUNDED"}
        if result.canonical_status not in valid_statuses:
            logger.warning(
                f"LLM returned invalid invoice status: {result.canonical_status}"
            )
            raise ValueError(f"Invalid canonical status: {result.canonical_status}")

        logger.info(
            f"Normalized invoice: ref={result.vendor_doc_ref}, "
            f"status={result.canonical_status}, "
            f"amount={result.currency} {result.total_amount}"
        )
        return result
