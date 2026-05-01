package webhook

import (
	"errors"
	"log"

	"github.com/chintanrokad/glacis-ingestion-service/database"
	"gorm.io/gorm"
)

// InsertResult represents the outcome of an insert operation.
type InsertResult struct {
	Event      *database.CarrierEvent
	IsDuplicate bool
}

// InsertEvent inserts a new carrier event into the database.
// Uses ON CONFLICT DO NOTHING to handle duplicate event hashes at the DB level.
func (r *Repository) InsertEvent(event *database.CarrierEvent) (*InsertResult, error) {
	result := r.db.Exec(`
		INSERT INTO carrier_events (id, vendor_name, event_hash, vendor_event_id, event_data, status, retry_count, created_at, updated_at)
		VALUES (?, ?, ?, ?, ?, ?, ?, NOW(), NOW())
		ON CONFLICT (event_hash) DO NOTHING`,
		event.ID, event.VendorName, event.EventHash, event.VendorEventID, event.EventData, event.Status, event.RetryCount,
	)

	if result.Error != nil {
		return nil, result.Error
	}

	// RowsAffected == 0 means the event_hash already existed (duplicate)
	if result.RowsAffected == 0 {
		log.Printf("Duplicate event detected (hash: %s)", event.EventHash)
		return &InsertResult{Event: event, IsDuplicate: true}, nil
	}

	return &InsertResult{Event: event, IsDuplicate: false}, nil
}

// GetEventByHash retrieves an event by its hash (for dedup checking).
func (r *Repository) GetEventByHash(eventHash string) (*database.CarrierEvent, error) {
	var event database.CarrierEvent
	result := r.db.Where("event_hash = ?", eventHash).First(&event)
	if result.Error != nil {
		if errors.Is(result.Error, gorm.ErrRecordNotFound) {
			return nil, nil
		}
		return nil, result.Error
	}
	return &event, nil
}
