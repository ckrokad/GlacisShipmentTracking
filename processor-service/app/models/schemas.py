from datetime import datetime
from decimal import Decimal
from typing import Generic, Optional, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


# ─── Pagination ──────────────────────────────────────────────────────

class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated response wrapper."""
    data: list[T]
    total: int
    limit: int
    offset: int


# ─── LLM Output Schemas ──────────────────────────────────────────────


class ClassificationResult(BaseModel):
    """Schema for the LLM classification output."""
    event_type: str = Field(..., description="shipment | invoice | unclassified")
    confidence: float = Field(..., ge=0.0, le=1.0)


class NormalizedShipment(BaseModel):
    """Schema for the LLM shipment normalization output."""
    carrier_name: Optional[str] = None
    carrier_scac: Optional[str] = None
    doc_type: Optional[str] = None
    doc_number: Optional[str] = None
    container_number: Optional[str] = None
    canonical_status: str
    external_status: str
    milestone_timestamp: str
    port_code: Optional[str] = None
    port_name: Optional[str] = None
    vessel_name: Optional[str] = None
    vessel_imo: Optional[str] = None
    voyage: Optional[str] = None
    consignee: Optional[str] = None
    shipper_ref: Optional[str] = None


class NormalizedInvoiceLineItem(BaseModel):
    """Schema for invoice line items from LLM output."""
    description: str
    amount: float
    currency: Optional[str] = None


class NormalizedInvoice(BaseModel):
    """Schema for the LLM invoice normalization output."""
    vendor_doc_ref: str
    carrier_name: Optional[str] = None
    linked_bl: Optional[str] = None
    canonical_status: str
    external_status: str
    milestone_timestamp: str
    currency: Optional[str] = None
    total_amount: Optional[float] = None
    remitter: Optional[str] = None
    due_at: Optional[str] = None
    memo: Optional[str] = None
    line_items: list[NormalizedInvoiceLineItem] = []


# ─── API Response Schemas ────────────────────────────────────────────

class MilestoneResponse(BaseModel):
    canonical_status: str
    external_status: str
    milestone_timestamp: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ShipmentResponse(BaseModel):
    id: UUID
    current_status: str
    carrier_name: Optional[str] = None
    carrier_scac: Optional[str] = None
    consignee: Optional[str] = None
    origin_port: Optional[str] = None
    discharge_port: Optional[str] = None
    containers: list[str] = []
    docs: list[dict] = []
    milestones: list[MilestoneResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvoiceLineItemResponse(BaseModel):
    description: str
    amount: Decimal
    currency: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class InvoiceResponse(BaseModel):
    id: UUID
    vendor_doc_ref: str
    current_status: str
    carrier_name: Optional[str] = None
    linked_bl: Optional[str] = None
    currency: Optional[str] = None
    total_amount: Optional[Decimal] = None
    remitter: Optional[str] = None
    memo: Optional[str] = None
    line_items: list[InvoiceLineItemResponse] = []
    milestones: list[MilestoneResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UnclassifiedEventResponse(BaseModel):
    id: int
    raw_event_id: Optional[UUID] = None
    event_data: dict
    reason: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
