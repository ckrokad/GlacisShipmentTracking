from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.models.schemas import (
    PaginatedResponse,
    ShipmentResponse,
    InvoiceResponse,
    UnclassifiedEventResponse,
)
from app.repositories.shipment_repo import ShipmentRepository
from app.repositories.invoice_repo import InvoiceRepository
from app.repositories.unclassified_repo import UnclassifiedRepository

router = APIRouter(prefix="/api/v1", tags=["query"])


# ─── Shipments ────────────────────────────────────────────────────────

@router.get("/shipments", response_model=PaginatedResponse[ShipmentResponse])
def get_shipments(
    limit: int = Query(default=20, ge=1, le=100, description="Items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    db: Session = Depends(get_db),
):
    """Get all processed shipments with their milestones (paginated)."""
    repo = ShipmentRepository(db)
    shipments = repo.get_all(limit=limit, offset=offset)
    total = repo.count()

    data = []
    for s in shipments:
        data.append(ShipmentResponse(
            id=s.id,
            current_status=s.current_status,
            carrier_name=s.carrier.name if s.carrier else None,
            carrier_scac=s.carrier.scac_code if s.carrier else None,
            consignee=s.consignee,
            origin_port=f"{s.origin_port.name} ({s.origin_port.code})" if s.origin_port else None,
            discharge_port=f"{s.discharge_port.name} ({s.discharge_port.code})" if s.discharge_port else None,
            containers=[c.container_number for c in s.containers],
            docs=[{"type": d.doc_type, "number": d.doc_number} for d in s.docs],
            milestones=[{
                "canonical_status": m.canonical_status,
                "external_status": m.external_status,
                "milestone_timestamp": m.milestone_timestamp,
                "created_at": m.created_at,
            } for m in s.milestones],
            created_at=s.created_at,
            updated_at=s.updated_at,
        ))

    return PaginatedResponse(data=data, total=total, limit=limit, offset=offset)


@router.get("/shipments/{shipment_id}", response_model=ShipmentResponse)
def get_shipment(shipment_id: UUID, db: Session = Depends(get_db)):
    """Get a specific shipment by ID."""
    repo = ShipmentRepository(db)
    s = repo.get_by_id(shipment_id)
    if not s:
        raise HTTPException(status_code=404, detail="Shipment not found")

    return ShipmentResponse(
        id=s.id,
        current_status=s.current_status,
        carrier_name=s.carrier.name if s.carrier else None,
        carrier_scac=s.carrier.scac_code if s.carrier else None,
        consignee=s.consignee,
        origin_port=f"{s.origin_port.name} ({s.origin_port.code})" if s.origin_port else None,
        discharge_port=f"{s.discharge_port.name} ({s.discharge_port.code})" if s.discharge_port else None,
        containers=[c.container_number for c in s.containers],
        docs=[{"type": d.doc_type, "number": d.doc_number} for d in s.docs],
        milestones=[{
            "canonical_status": m.canonical_status,
            "external_status": m.external_status,
            "milestone_timestamp": m.milestone_timestamp,
            "created_at": m.created_at,
        } for m in s.milestones],
        created_at=s.created_at,
        updated_at=s.updated_at,
    )


# ─── Invoices ─────────────────────────────────────────────────────────

@router.get("/invoices", response_model=PaginatedResponse[InvoiceResponse])
def get_invoices(
    limit: int = Query(default=20, ge=1, le=100, description="Items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    db: Session = Depends(get_db),
):
    """Get all processed invoices with their milestones (paginated)."""
    repo = InvoiceRepository(db)
    invoices = repo.get_all(limit=limit, offset=offset)
    total = repo.count()

    data = []
    for inv in invoices:
        data.append(InvoiceResponse(
            id=inv.id,
            vendor_doc_ref=inv.vendor_doc_ref,
            current_status=inv.current_status,
            carrier_name=inv.carrier.name if inv.carrier else None,
            linked_bl=inv.linked_bl,
            currency=inv.currency,
            total_amount=inv.total_amount,
            remitter=inv.remitter,
            memo=inv.memo,
            line_items=[{
                "description": li.description,
                "amount": li.amount,
                "currency": li.currency,
            } for li in inv.line_items],
            milestones=[{
                "canonical_status": m.canonical_status,
                "external_status": m.external_status,
                "milestone_timestamp": m.milestone_timestamp,
                "created_at": m.created_at,
            } for m in inv.milestones],
            created_at=inv.created_at,
            updated_at=inv.updated_at,
        ))

    return PaginatedResponse(data=data, total=total, limit=limit, offset=offset)


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(invoice_id: UUID, db: Session = Depends(get_db)):
    """Get a specific invoice by ID."""
    repo = InvoiceRepository(db)
    inv = repo.get_by_id(invoice_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")

    return InvoiceResponse(
        id=inv.id,
        vendor_doc_ref=inv.vendor_doc_ref,
        current_status=inv.current_status,
        carrier_name=inv.carrier.name if inv.carrier else None,
        linked_bl=inv.linked_bl,
        currency=inv.currency,
        total_amount=inv.total_amount,
        remitter=inv.remitter,
        memo=inv.memo,
        line_items=[{
            "description": li.description,
            "amount": li.amount,
            "currency": li.currency,
        } for li in inv.line_items],
        milestones=[{
            "canonical_status": m.canonical_status,
            "external_status": m.external_status,
            "milestone_timestamp": m.milestone_timestamp,
            "created_at": m.created_at,
        } for m in inv.milestones],
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


# ─── Unclassified Events ─────────────────────────────────────────────

@router.get("/unclassified", response_model=PaginatedResponse[UnclassifiedEventResponse])
def get_unclassified_events(
    limit: int = Query(default=20, ge=1, le=100, description="Items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    db: Session = Depends(get_db),
):
    """Get all unclassified events (paginated)."""
    repo = UnclassifiedRepository(db)
    events = repo.get_all(limit=limit, offset=offset)
    total = repo.count()

    data = [
        UnclassifiedEventResponse(
            id=e.id,
            raw_event_id=e.raw_event_id,
            event_data=e.event_data,
            reason=e.reason,
            created_at=e.created_at,
        )
        for e in events
    ]

    return PaginatedResponse(data=data, total=total, limit=limit, offset=offset)
