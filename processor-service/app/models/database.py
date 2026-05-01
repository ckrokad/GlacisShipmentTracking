from datetime import datetime

import uuid
import uuid_utils

from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
    BigInteger,
    Numeric,
    DateTime,
    ForeignKey,
    JSON,
    create_engine,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

from app.config import settings

Base = declarative_base()

engine = create_engine(
    settings.database_url,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db():
    """Dependency that provides a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ─── Ingestion Table (shared with Go service) ─────────────────────────

class CarrierEvent(Base):
    __tablename__ = "carrier_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.UUID(str(uuid_utils.uuid7())))
    vendor_name = Column(String(255), nullable=True)
    event_hash = Column(String(64), nullable=False, unique=True)
    vendor_event_id = Column(String(255), nullable=True)
    event_data = Column(JSON, nullable=False)
    status = Column(String(20), nullable=False, default="queued")
    classification = Column(String(20), nullable=True)
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ─── Lookup Tables ────────────────────────────────────────────────────

class Port(Base):
    __tablename__ = "ports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    code = Column(String(10), nullable=False, unique=True)


class Carrier(Base):
    __tablename__ = "carriers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    scac_code = Column(String(10), unique=True, nullable=True)


# ─── Shipment Domain ─────────────────────────────────────────────────

class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.UUID(str(uuid_utils.uuid7())))
    carrier_id = Column(Integer, ForeignKey("carriers.id"), nullable=True)
    current_status = Column(String(30), nullable=False, default="PICKED_UP")
    origin_port_id = Column(Integer, ForeignKey("ports.id"), nullable=True)
    discharge_port_id = Column(Integer, ForeignKey("ports.id"), nullable=True)
    consignee = Column(String(255), nullable=True)
    vessel_info = Column(JSON, nullable=True)
    shipper_ref = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    carrier = relationship("Carrier", lazy="joined")
    origin_port = relationship("Port", foreign_keys=[origin_port_id], lazy="joined")
    discharge_port = relationship("Port", foreign_keys=[discharge_port_id], lazy="joined")
    containers = relationship("ShipmentContainer", back_populates="shipment", lazy="joined")
    docs = relationship("ShipmentDoc", back_populates="shipment", lazy="joined")
    milestones = relationship("ShipmentMilestone", back_populates="shipment", lazy="joined",
                              order_by="ShipmentMilestone.milestone_timestamp")


class ShipmentContainer(Base):
    __tablename__ = "shipment_containers"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    shipment_id = Column(UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"))
    container_number = Column(String(20), nullable=False)

    shipment = relationship("Shipment", back_populates="containers")


class ShipmentDoc(Base):
    __tablename__ = "shipment_docs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    shipment_id = Column(UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"))
    doc_type = Column(String(10), nullable=False)
    doc_number = Column(String(50), nullable=False)

    shipment = relationship("Shipment", back_populates="docs")


class ShipmentMilestone(Base):
    __tablename__ = "shipment_milestones"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    shipment_id = Column(UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"))
    raw_event_id = Column(UUID(as_uuid=True), ForeignKey("carrier_events.id"), nullable=True)
    canonical_status = Column(String(30), nullable=False)
    external_status = Column(Text, nullable=False)
    milestone_timestamp = Column(DateTime, nullable=False)
    port_id = Column(Integer, ForeignKey("ports.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    shipment = relationship("Shipment", back_populates="milestones")


# ─── Invoice Domain ──────────────────────────────────────────────────

class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: uuid.UUID(str(uuid_utils.uuid7())))
    vendor_doc_ref = Column(String(100), nullable=False, unique=True)
    carrier_id = Column(Integer, ForeignKey("carriers.id"), nullable=True)
    linked_bl = Column(String(50), nullable=True)
    current_status = Column(String(20), nullable=False, default="ISSUED")
    currency = Column(String(10), nullable=True)
    total_amount = Column(Numeric(15, 2), nullable=True)
    remitter = Column(String(255), nullable=True)
    due_at = Column(DateTime, nullable=True)
    memo = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    carrier = relationship("Carrier", lazy="joined")
    line_items = relationship("InvoiceLineItem", back_populates="invoice", lazy="joined")
    milestones = relationship("InvoiceMilestone", back_populates="invoice", lazy="joined",
                              order_by="InvoiceMilestone.milestone_timestamp")


class InvoiceLineItem(Base):
    __tablename__ = "invoice_line_items"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"))
    description = Column(Text, nullable=False)
    amount = Column(Numeric(15, 2), nullable=False)
    currency = Column(String(10), nullable=True)

    invoice = relationship("Invoice", back_populates="line_items")


class InvoiceMilestone(Base):
    __tablename__ = "invoice_milestones"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"))
    raw_event_id = Column(UUID(as_uuid=True), ForeignKey("carrier_events.id"), nullable=True)
    canonical_status = Column(String(20), nullable=False)
    external_status = Column(Text, nullable=False)
    milestone_timestamp = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    invoice = relationship("Invoice", back_populates="milestones")


# ─── Unclassified Events ─────────────────────────────────────────────

class UnclassifiedEvent(Base):
    __tablename__ = "unclassified_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    raw_event_id = Column(UUID(as_uuid=True), ForeignKey("carrier_events.id"), nullable=True)
    event_data = Column(JSON, nullable=False)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
