import logging
import uuid
import uuid_utils
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.database import (
    Carrier,
    Port,
    Shipment,
    ShipmentContainer,
    ShipmentDoc,
    ShipmentMilestone,
)
from app.models.schemas import NormalizedShipment
from app.services.state_machine import can_transition_shipment

logger = logging.getLogger(__name__)


class ShipmentService:
    """Handles shipment entity matching, creation, and state transitions."""

    def __init__(self, db: Session):
        self.db = db

    def process_shipment(
        self, normalized: NormalizedShipment, raw_event_id: uuid.UUID
    ) -> Shipment:
        """
        Process a normalized shipment event:
        1. Find or create carrier and port
        2. Match existing shipment by BL + container (entity resolution)
        3. Create or update shipment
        4. Apply state machine (forward-only transitions)
        5. Record milestone

        Returns:
            The created or updated Shipment
        """
        # Step 1: Find or create carrier
        carrier = self._find_or_create_carrier(
            normalized.carrier_name, normalized.carrier_scac
        )

        # Step 2: Find or create port
        port = self._find_or_create_port(
            normalized.port_code, normalized.port_name
        )

        # Step 3: Entity matching — find existing shipment
        shipment = self._find_shipment(
            normalized.doc_type, normalized.doc_number, normalized.container_number
        )

        if shipment:
            logger.info(f"Matched existing shipment: {shipment.id}")
            # Step 4: Apply state machine
            if can_transition_shipment(shipment.current_status, normalized.canonical_status):
                shipment.current_status = normalized.canonical_status
                shipment.updated_at = datetime.utcnow()

            # Update fields that may have new info
            if normalized.consignee and not shipment.consignee:
                shipment.consignee = normalized.consignee
            if normalized.vessel_name:
                shipment.vessel_info = {
                    "name": normalized.vessel_name,
                    "imo": normalized.vessel_imo,
                    "voyage": normalized.voyage,
                }
            if normalized.shipper_ref and not shipment.shipper_ref:
                shipment.shipper_ref = normalized.shipper_ref
            
            # If the shipment was found via doc but is missing the container, add it
            if normalized.container_number:
                existing_containers = [c.container_number for c in shipment.containers]
                if normalized.container_number not in existing_containers:
                    self.db.add(ShipmentContainer(
                        shipment_id=shipment.id,
                        container_number=normalized.container_number,
                    ))

            # If the shipment was found via container but is missing the doc, add it
            if normalized.doc_type and normalized.doc_number:
                existing_docs = [f"{d.doc_type}:{d.doc_number}" for d in shipment.docs]
                if f"{normalized.doc_type}:{normalized.doc_number}" not in existing_docs:
                    self.db.add(ShipmentDoc(
                        shipment_id=shipment.id,
                        doc_type=normalized.doc_type,
                        doc_number=normalized.doc_number,
                    ))
        else:
            # Step 3b: Create new shipment
            logger.info("Creating new shipment")
            shipment = Shipment(
                id=uuid.UUID(str(uuid_utils.uuid7())),
                carrier_id=carrier.id if carrier else None,
                current_status=normalized.canonical_status,
                consignee=normalized.consignee,
                shipper_ref=normalized.shipper_ref,
                vessel_info={
                    "name": normalized.vessel_name,
                    "imo": normalized.vessel_imo,
                    "voyage": normalized.voyage,
                } if normalized.vessel_name else None,
            )

            # Set port based on status
            if port:
                if normalized.canonical_status in ("PICKED_UP", "IN_TRANSIT"):
                    shipment.origin_port_id = port.id
                elif normalized.canonical_status in ("OUT_FOR_DELIVERY", "DELIVERED"):
                    shipment.discharge_port_id = port.id

            self.db.add(shipment)
            self.db.flush()  # Get the ID

            # Add container
            if normalized.container_number:
                container = ShipmentContainer(
                    shipment_id=shipment.id,
                    container_number=normalized.container_number,
                )
                self.db.add(container)

            # Add document
            if normalized.doc_type and normalized.doc_number:
                doc = ShipmentDoc(
                    shipment_id=shipment.id,
                    doc_type=normalized.doc_type,
                    doc_number=normalized.doc_number,
                )
                self.db.add(doc)

        # Step 5: Always record the milestone (append-only log)
        milestone_ts = self._parse_timestamp(normalized.milestone_timestamp)
        milestone = ShipmentMilestone(
            shipment_id=shipment.id,
            raw_event_id=raw_event_id,
            canonical_status=normalized.canonical_status,
            external_status=normalized.external_status,
            milestone_timestamp=milestone_ts,
            port_id=port.id if port else None,
        )
        self.db.add(milestone)

        self.db.commit()
        logger.info(
            f"Shipment {shipment.id}: milestone recorded "
            f"(status={normalized.canonical_status}, "
            f"current_status={shipment.current_status})"
        )
        return shipment

    def _find_shipment(
        self,
        doc_type: Optional[str],
        doc_number: Optional[str],
        container_number: Optional[str],
    ) -> Optional[Shipment]:
        """
        Find an existing shipment by BL number + container number.
        Priority: HBL > MBL. Falls back to doc_number alone if no container match.
        """
        if not doc_type or not doc_number:
            return None

        # Find shipment by document
        doc = (
            self.db.query(ShipmentDoc)
            .filter(
                ShipmentDoc.doc_type == doc_type,
                ShipmentDoc.doc_number == doc_number,
            )
            .first()
        )

        if doc:
            return self.db.query(Shipment).get(doc.shipment_id)

        return None

    def _find_or_create_carrier(
        self, name: Optional[str], scac: Optional[str]
    ) -> Optional[Carrier]:
        """Find carrier by SCAC code or name, create if not found."""
        if not name and not scac:
            return None

        carrier = None
        if scac:
            carrier = self.db.query(Carrier).filter(Carrier.scac_code == scac).first()
        if not carrier and name:
            carrier = self.db.query(Carrier).filter(Carrier.name == name).first()

        if not carrier:
            carrier = Carrier(name=name or scac, scac_code=scac)
            self.db.add(carrier)
            self.db.flush()

        return carrier

    def _find_or_create_port(
        self, code: Optional[str], name: Optional[str]
    ) -> Optional[Port]:
        """Find port by code, create if not found."""
        if not code:
            return None

        port = self.db.query(Port).filter(Port.code == code).first()
        if not port:
            port = Port(code=code, name=name or code)
            self.db.add(port)
            self.db.flush()

        return port

    def _parse_timestamp(self, ts_string: str) -> datetime:
        """Parse various timestamp formats from vendors into datetime."""
        from dateutil import parser
        try:
            return parser.parse(ts_string)
        except (ValueError, TypeError):
            logger.warning(f"Failed to parse timestamp: {ts_string}, using now()")
            return datetime.utcnow()
