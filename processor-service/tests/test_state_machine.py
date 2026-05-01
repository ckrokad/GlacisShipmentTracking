"""
Tests for the state machine — the highest-risk logic in the system.
Validates that out-of-order events don't regress shipment/invoice states.
"""
import pytest

from app.services.state_machine import (
    can_transition_shipment,
    can_transition_invoice,
    SHIPMENT_STATE_ORDINAL,
    INVOICE_STATE_ORDINAL,
)


# ─── Shipment State Machine Tests ────────────────────────────────────

class TestShipmentStateMachine:
    """Test forward-only state transitions for shipments."""

    def test_forward_transition_picked_up_to_in_transit(self):
        """Normal forward transition should be allowed."""
        assert can_transition_shipment("PICKED_UP", "IN_TRANSIT") is True

    def test_forward_transition_in_transit_to_delivered(self):
        """Skipping states should be allowed (events can arrive out of order)."""
        assert can_transition_shipment("IN_TRANSIT", "DELIVERED") is True

    def test_forward_transition_full_sequence(self):
        """Complete lifecycle should work step by step."""
        assert can_transition_shipment("PICKED_UP", "IN_TRANSIT") is True
        assert can_transition_shipment("IN_TRANSIT", "OUT_FOR_DELIVERY") is True
        assert can_transition_shipment("OUT_FOR_DELIVERY", "DELIVERED") is True

    def test_backward_transition_blocked(self):
        """OUT-OF-ORDER: A stale PICKED_UP after IN_TRANSIT should NOT update status."""
        assert can_transition_shipment("IN_TRANSIT", "PICKED_UP") is False

    def test_backward_transition_delivered_to_in_transit(self):
        """Once DELIVERED, nothing should regress the state."""
        assert can_transition_shipment("DELIVERED", "IN_TRANSIT") is False
        assert can_transition_shipment("DELIVERED", "PICKED_UP") is False
        assert can_transition_shipment("DELIVERED", "OUT_FOR_DELIVERY") is False

    def test_same_state_transition_blocked(self):
        """Same state should not trigger an update."""
        assert can_transition_shipment("IN_TRANSIT", "IN_TRANSIT") is False

    def test_all_states_have_ordinals(self):
        """All canonical states should have ordinal values defined."""
        expected = {"PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"}
        assert set(SHIPMENT_STATE_ORDINAL.keys()) == expected

    def test_ordinals_are_strictly_increasing(self):
        """Ordinals must be strictly increasing in lifecycle order."""
        states = ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"]
        for i in range(len(states) - 1):
            assert SHIPMENT_STATE_ORDINAL[states[i]] < SHIPMENT_STATE_ORDINAL[states[i + 1]]


# ─── Invoice State Machine Tests ─────────────────────────────────────

class TestInvoiceStateMachine:
    """Test state transitions for invoices including branching paths."""

    def test_issued_to_paid(self):
        """Normal payment flow."""
        assert can_transition_invoice("ISSUED", "PAID") is True

    def test_issued_to_voided(self):
        """Cancellation before payment."""
        assert can_transition_invoice("ISSUED", "VOIDED") is True

    def test_paid_to_refunded(self):
        """Refund after payment."""
        assert can_transition_invoice("PAID", "REFUNDED") is True

    def test_backward_paid_to_issued(self):
        """Once PAID, should not go back to ISSUED."""
        assert can_transition_invoice("PAID", "ISSUED") is False

    def test_voided_is_terminal(self):
        """VOIDED is a terminal state — no transitions allowed."""
        assert can_transition_invoice("VOIDED", "PAID") is False
        assert can_transition_invoice("VOIDED", "ISSUED") is False

    def test_refunded_is_terminal(self):
        """REFUNDED is a terminal state — no transitions allowed."""
        assert can_transition_invoice("REFUNDED", "PAID") is False
        assert can_transition_invoice("REFUNDED", "ISSUED") is False

    def test_out_of_order_issued_after_paid(self):
        """OUT-OF-ORDER: ISSUED arriving after PAID should not regress state."""
        assert can_transition_invoice("PAID", "ISSUED") is False

    def test_voided_cannot_be_refunded(self):
        """VOIDED invoices cannot be refunded (they were never paid)."""
        assert can_transition_invoice("VOIDED", "REFUNDED") is False
