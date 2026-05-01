"""
Tests for JSON canonicalization and hash computation.
Validates that the dedup mechanism works correctly.
"""
import pytest
import json
import hashlib


def canonicalize_json(data: bytes) -> bytes:
    """Python implementation matching the Go service's canonicalization logic."""
    obj = json.loads(data)
    canonical = sort_keys(obj)
    return json.dumps(canonical, separators=(",", ":"), sort_keys=True).encode()


def sort_keys(v):
    """Recursively sort dictionary keys."""
    if isinstance(v, dict):
        return {k: sort_keys(v[k]) for k in sorted(v.keys())}
    elif isinstance(v, list):
        return [sort_keys(item) for item in v]
    return v


def compute_hash(data: bytes) -> str:
    """Compute SHA-256 hash matching the Go service."""
    return hashlib.sha256(data).hexdigest()


class TestJSONCanonicalization:
    """Test that JSON canonicalization produces deterministic output."""

    def test_same_payload_different_key_order(self):
        """Two JSON objects with same data but different key order should hash identically."""
        payload_a = b'{"carrier_scac": "MAEU", "event_msg_id": "EVT-001", "container": "MSKU7748112"}'
        payload_b = b'{"container": "MSKU7748112", "carrier_scac": "MAEU", "event_msg_id": "EVT-001"}'

        hash_a = compute_hash(canonicalize_json(payload_a))
        hash_b = compute_hash(canonicalize_json(payload_b))

        assert hash_a == hash_b

    def test_different_payloads_produce_different_hashes(self):
        """Different payloads should produce different hashes."""
        payload_a = b'{"event_msg_id": "EVT-001"}'
        payload_b = b'{"event_msg_id": "EVT-002"}'

        hash_a = compute_hash(canonicalize_json(payload_a))
        hash_b = compute_hash(canonicalize_json(payload_b))

        assert hash_a != hash_b

    def test_nested_object_key_order(self):
        """Nested objects should also have their keys sorted."""
        payload_a = b'{"transport_doc": {"number": "MAEU240498712", "type": "MBL"}}'
        payload_b = b'{"transport_doc": {"type": "MBL", "number": "MAEU240498712"}}'

        hash_a = compute_hash(canonicalize_json(payload_a))
        hash_b = compute_hash(canonicalize_json(payload_b))

        assert hash_a == hash_b

    def test_whitespace_does_not_affect_hash(self):
        """Extra whitespace should not change the hash."""
        payload_compact = b'{"key":"value"}'
        payload_pretty = b'{\n  "key": "value"\n}'

        hash_a = compute_hash(canonicalize_json(payload_compact))
        hash_b = compute_hash(canonicalize_json(payload_pretty))

        assert hash_a == hash_b

    def test_array_order_preserved(self):
        """Array element order should be preserved (it's semantically meaningful)."""
        payload_a = b'{"items": ["a", "b", "c"]}'
        payload_b = b'{"items": ["c", "b", "a"]}'

        hash_a = compute_hash(canonicalize_json(payload_a))
        hash_b = compute_hash(canonicalize_json(payload_b))

        # Arrays with different order ARE different payloads
        assert hash_a != hash_b

    def test_real_maersk_payload_deterministic(self):
        """Real-world Maersk payload should produce consistent hash."""
        payload = json.dumps({
            "carrier_scac": "MAEU",
            "event_msg_id": "MAEU-EVT-2026-04-22-0001",
            "transport_doc": {"type": "MBL", "number": "MAEU240498712"},
            "container": "MSKU7748112",
            "milestone": "Loaded onboard and sailed",
            "milestone_at": "2026-04-21T22:47:00+08:00",
            "port": {"code": "CNSHA", "name": "Shanghai"},
        }).encode()

        hash_1 = compute_hash(canonicalize_json(payload))
        hash_2 = compute_hash(canonicalize_json(payload))

        assert hash_1 == hash_2
        assert len(hash_1) == 64  # SHA-256 produces 64 hex chars


class TestDuplicateDetection:
    """Test the overall dedup strategy."""

    def test_exact_duplicate_detected(self):
        """Exact same payload should produce same hash."""
        payload = b'{"event_msg_id": "EVT-001", "milestone": "Loaded onboard"}'

        hash_1 = compute_hash(canonicalize_json(payload))
        hash_2 = compute_hash(canonicalize_json(payload))

        assert hash_1 == hash_2

    def test_vendor_sends_reordered_json(self):
        """Common scenario: vendor sends same data but JSON library orders keys differently."""
        send_1 = b'{"event_msg_id": "EVT-001", "carrier_scac": "MAEU", "container": "MSKU7748112"}'
        send_2 = b'{"carrier_scac": "MAEU", "container": "MSKU7748112", "event_msg_id": "EVT-001"}'
        send_3 = b'{"container": "MSKU7748112", "event_msg_id": "EVT-001", "carrier_scac": "MAEU"}'

        hashes = [
            compute_hash(canonicalize_json(send_1)),
            compute_hash(canonicalize_json(send_2)),
            compute_hash(canonicalize_json(send_3)),
        ]

        # All three sends are the same logical event — should produce same hash
        assert len(set(hashes)) == 1
