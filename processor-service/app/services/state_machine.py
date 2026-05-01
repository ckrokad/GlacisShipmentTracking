import logging

logger = logging.getLogger(__name__)


# ─── Shipment State Machine ──────────────────────────────────────────

SHIPMENT_STATE_ORDINAL = {
    "PICKED_UP": 1,
    "IN_TRANSIT": 2,
    "OUT_FOR_DELIVERY": 3,
    "DELIVERED": 4,
}


def can_transition_shipment(current_status: str, new_status: str) -> bool:
    """
    Determine if a shipment state transition is valid.
    Only forward transitions are allowed (higher ordinal).

    Args:
        current_status: The current canonical status
        new_status: The proposed new status

    Returns:
        True if the transition should update current_status
    """
    current_ordinal = SHIPMENT_STATE_ORDINAL.get(current_status, 0)
    new_ordinal = SHIPMENT_STATE_ORDINAL.get(new_status, 0)

    if new_ordinal > current_ordinal:
        logger.info(
            f"Shipment state transition: {current_status}({current_ordinal}) "
            f"→ {new_status}({new_ordinal}) ✓"
        )
        return True

    logger.info(
        f"Shipment state transition blocked: {current_status}({current_ordinal}) "
        f"→ {new_status}({new_ordinal}) ✗ (not a forward transition)"
    )
    return False


# ─── Invoice State Machine ───────────────────────────────────────────

INVOICE_STATE_ORDINAL = {
    "ISSUED": 1,
    "PAID": 2,
    "VOIDED": 2,  # Alternative path from ISSUED
    "REFUNDED": 3,  # Can only follow PAID
}

# Valid transitions for invoices (source → allowed targets)
INVOICE_VALID_TRANSITIONS = {
    "ISSUED": {"PAID", "VOIDED"},
    "PAID": {"REFUNDED"},
    "VOIDED": set(),     # Terminal state
    "REFUNDED": set(),   # Terminal state
}


def can_transition_invoice(current_status: str, new_status: str) -> bool:
    """
    Determine if an invoice state transition is valid.
    Invoices have branching paths (ISSUED → PAID or VOIDED),
    so we check valid transition paths strictly.

    Args:
        current_status: The current canonical status
        new_status: The proposed new status

    Returns:
        True if the transition should update current_status
    """
    # Check if the new status is reachable from current via valid transitions
    allowed = INVOICE_VALID_TRANSITIONS.get(current_status, set())

    if new_status in allowed:
        logger.info(
            f"Invoice state transition: {current_status} → {new_status} ✓"
        )
        return True

    # For out-of-order: allow forward ordinal jumps ONLY if the path is valid
    # e.g., ISSUED → REFUNDED (skipping PAID) should still be allowed
    # but VOIDED → REFUNDED should NOT (different branch)
    current_ordinal = INVOICE_STATE_ORDINAL.get(current_status, 0)
    new_ordinal = INVOICE_STATE_ORDINAL.get(new_status, 0)

    if new_ordinal > current_ordinal:
        # Verify this isn't a cross-branch transition
        # REFUNDED can only come after PAID, not after VOIDED
        if new_status == "REFUNDED" and current_status != "PAID":
            logger.info(
                f"Invoice state transition blocked: {current_status} → {new_status} ✗ "
                f"(REFUNDED only valid after PAID)"
            )
            return False

        logger.info(
            f"Invoice state transition (ordinal): {current_status}({current_ordinal}) "
            f"→ {new_status}({new_ordinal}) ✓"
        )
        return True

    logger.info(
        f"Invoice state transition blocked: {current_status} → {new_status} ✗"
    )
    return False
