package webhook

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"log"
	"sort"

	"github.com/chintanrokad/glacis-ingestion-service/database"
	"github.com/google/uuid"
)

// ProcessWebhook handles the core business logic:
// 1. Canonicalize the JSON payload
// 2. Compute SHA-256 hash for dedup
// 3. Extract vendor event ID if available
// 4. Insert into DB (ON CONFLICT handles duplicates)
// 5. Publish to Redis Stream for async processing
func (s *Service) ProcessWebhook(ctx context.Context, rawPayload []byte) (*database.CarrierEvent, bool, error) {
	// Step 1: Canonicalize JSON (sort keys, compact)
	canonicalJSON, err := canonicalizeJSON(rawPayload)
	if err != nil {
		return nil, false, fmt.Errorf("failed to canonicalize JSON: %w", err)
	}

	// Step 2: Compute SHA-256 hash
	eventHash := computeHash(canonicalJSON)

	// Step 3: Extract vendor event ID and vendor name
	vendorEventID := extractVendorEventID(rawPayload)
	vendorName := extractVendorName(rawPayload)

	// Step 4: Build the event record
	event := &database.CarrierEvent{
		ID:            uuid.Must(uuid.NewV7()),
		VendorName:    vendorName,
		EventHash:     eventHash,
		VendorEventID: vendorEventID,
		EventData:     string(rawPayload),
		Status:        "queued",
	}

	// Step 5: Insert into DB (dedup handled by ON CONFLICT)
	result, err := s.repo.InsertEvent(event)
	if err != nil {
		return nil, false, fmt.Errorf("failed to insert event: %w", err)
	}

	// If duplicate, return early with success (idempotent)
	if result.IsDuplicate {
		return result.Event, true, nil
	}

	// Step 6: Publish to Redis Stream for async processing
	if err := s.redisClient.PublishEvent(ctx, event.ID.String()); err != nil {
		// Event is safely stored in DB with status='queued'
		// A recovery worker can re-publish orphaned events later
		log.Printf("WARNING: Event %s saved to DB but failed to publish to Redis: %v", event.ID, err)
	}

	return event, false, nil
}

// canonicalizeJSON sorts JSON keys recursively and produces a deterministic representation.
// This ensures the same logical payload always produces the same hash, regardless of key order.
func canonicalizeJSON(data []byte) ([]byte, error) {
	var obj interface{}
	if err := json.Unmarshal(data, &obj); err != nil {
		return nil, err
	}

	canonical := sortKeys(obj)
	return json.Marshal(canonical)
}

// sortKeys recursively sorts map keys for deterministic JSON output.
func sortKeys(v interface{}) interface{} {
	switch val := v.(type) {
	case map[string]interface{}:
		sorted := make(map[string]interface{})
		keys := make([]string, 0, len(val))
		for k := range val {
			keys = append(keys, k)
		}
		sort.Strings(keys)
		for _, k := range keys {
			sorted[k] = sortKeys(val[k])
		}
		return sorted
	case []interface{}:
		for i, item := range val {
			val[i] = sortKeys(item)
		}
		return val
	default:
		return v
	}
}

// computeHash computes a SHA-256 hash of the given bytes and returns it as a hex string.
func computeHash(data []byte) string {
	hash := sha256.Sum256(data)
	return fmt.Sprintf("%x", hash)
}

// extractVendorEventID attempts to find a vendor-specific event ID from known fields.
func extractVendorEventID(data []byte) *string {
	var payload map[string]interface{}
	if err := json.Unmarshal(data, &payload); err != nil {
		return nil
	}

	// Try known vendor event ID fields in priority order
	knownFields := []string{
		"event_msg_id",   // Maersk
		"event_id",       // ONE
		"advisory_id",    // Marine traffic
	}

	for _, field := range knownFields {
		if val, ok := payload[field]; ok {
			if strVal, ok := val.(string); ok {
				return &strVal
			}
		}
	}

	// For invoice events: composite key of doc_ref + transaction.kind
	if docRef, ok := payload["doc_ref"]; ok {
		if txn, ok := payload["transaction"].(map[string]interface{}); ok {
			if kind, ok := txn["kind"]; ok {
				composite := fmt.Sprintf("%v:%v", docRef, kind)
				return &composite
			}
		}
	}

	return nil
}

// extractVendorName attempts to identify the vendor/source from the payload.
func extractVendorName(data []byte) *string {
	var payload map[string]interface{}
	if err := json.Unmarshal(data, &payload); err != nil {
		return nil
	}

	// Try known vendor name fields
	knownFields := []string{
		"carrier_scac",  // Shipping carriers
		"source",        // GlobalFreightPay
		"issuer",        // Marine traffic
		"carrier",       // Generic carrier field
	}

	for _, field := range knownFields {
		if val, ok := payload[field]; ok {
			if strVal, ok := val.(string); ok {
				return &strVal
			}
		}
	}

	return nil
}
