"""
Tests for the LLM output schema validation.
Ensures Pydantic models correctly validate and reject LLM responses.
"""
import pytest

from app.models.schemas import (
    ClassificationResult,
    NormalizedShipment,
    NormalizedInvoice,
    NormalizedInvoiceLineItem,
)
from pydantic import ValidationError


class TestClassificationResult:
    """Test classification output validation."""

    def test_valid_shipment_classification(self):
        result = ClassificationResult(event_type="shipment", confidence=0.95)
        assert result.event_type == "shipment"
        assert result.confidence == 0.95

    def test_valid_invoice_classification(self):
        result = ClassificationResult(event_type="invoice", confidence=0.88)
        assert result.event_type == "invoice"

    def test_valid_unclassified(self):
        result = ClassificationResult(event_type="unclassified", confidence=0.72)
        assert result.event_type == "unclassified"

    def test_confidence_out_of_range_high(self):
        with pytest.raises(ValidationError):
            ClassificationResult(event_type="shipment", confidence=1.5)

    def test_confidence_out_of_range_low(self):
        with pytest.raises(ValidationError):
            ClassificationResult(event_type="shipment", confidence=-0.1)

    def test_missing_event_type(self):
        with pytest.raises(ValidationError):
            ClassificationResult(confidence=0.9)

    def test_missing_confidence(self):
        with pytest.raises(ValidationError):
            ClassificationResult(event_type="shipment")


class TestNormalizedShipment:
    """Test shipment normalization schema validation."""

    def test_valid_shipment(self):
        result = NormalizedShipment(
            carrier_name="Maersk",
            carrier_scac="MAEU",
            doc_type="MBL",
            doc_number="MAEU240498712",
            container_number="MSKU7748112",
            canonical_status="IN_TRANSIT",
            external_status="Loaded onboard and sailed",
            milestone_timestamp="2026-04-21T22:47:00+08:00",
            port_code="CNSHA",
            port_name="Shanghai",
        )
        assert result.canonical_status == "IN_TRANSIT"
        assert result.container_number == "MSKU7748112"

    def test_minimal_shipment(self):
        """Only required fields should be needed."""
        result = NormalizedShipment(
            canonical_status="PICKED_UP",
            external_status="Container picked up",
            milestone_timestamp="2026-04-19T11:15:00+08:00",
        )
        assert result.carrier_name is None
        assert result.container_number is None

    def test_missing_required_fields(self):
        with pytest.raises(ValidationError):
            NormalizedShipment(
                carrier_name="Maersk",
                # Missing canonical_status, external_status, milestone_timestamp
            )


class TestNormalizedInvoice:
    """Test invoice normalization schema validation."""

    def test_valid_invoice_with_line_items(self):
        result = NormalizedInvoice(
            vendor_doc_ref="GFP-INV-2026-Q2-08821",
            carrier_name="Hapag-Lloyd AG",
            linked_bl="HLCU2604OCEAN221",
            canonical_status="ISSUED",
            external_status="freight invoice raised",
            milestone_timestamp="2026-04-15T09:00:00+02:00",
            currency="EUR",
            total_amount=24350.75,
            line_items=[
                NormalizedInvoiceLineItem(
                    description="Ocean freight Shanghai → Hamburg",
                    amount=21000.00,
                    currency="EUR",
                ),
                NormalizedInvoiceLineItem(
                    description="THC",
                    amount=1850.75,
                    currency="EUR",
                ),
            ],
        )
        assert result.total_amount == 24350.75
        assert len(result.line_items) == 2

    def test_invoice_with_no_line_items(self):
        """PAID events may not include line items."""
        result = NormalizedInvoice(
            vendor_doc_ref="GFP-INV-2026-Q2-08821",
            canonical_status="PAID",
            external_status="settled in full",
            milestone_timestamp="2026-04-22T18:47:11+02:00",
        )
        assert result.line_items == []
        assert result.carrier_name is None

    def test_missing_vendor_doc_ref(self):
        with pytest.raises(ValidationError):
            NormalizedInvoice(
                canonical_status="ISSUED",
                external_status="invoice raised",
                milestone_timestamp="2026-04-15T09:00:00+02:00",
                # Missing vendor_doc_ref — required
            )
