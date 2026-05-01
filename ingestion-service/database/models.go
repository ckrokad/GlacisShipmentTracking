package database

import (
	"time"

	"github.com/google/uuid"
	"gorm.io/gorm"
)

// CarrierEvent represents a raw webhook event stored in the carrier_events table.
type CarrierEvent struct {
	ID             uuid.UUID      `gorm:"type:uuid;primaryKey;default:gen_random_uuid()" json:"id"`
	VendorName     *string        `gorm:"type:varchar(255)" json:"vendor_name"`
	EventHash      string         `gorm:"type:varchar(64);not null;uniqueIndex:uq_event_hash" json:"event_hash"`
	VendorEventID  *string        `gorm:"type:varchar(255)" json:"vendor_event_id"`
	EventData      string         `gorm:"type:jsonb;not null" json:"event_data"`
	Status         string         `gorm:"type:varchar(20);not null;default:'queued'" json:"status"`
	Classification *string        `gorm:"type:varchar(20)" json:"classification"`
	ErrorMessage   *string        `gorm:"type:text" json:"error_message"`
	RetryCount     int            `gorm:"default:0" json:"retry_count"`
	CreatedAt      time.Time      `gorm:"autoCreateTime" json:"created_at"`
	UpdatedAt      time.Time      `gorm:"autoUpdateTime" json:"updated_at"`
}

// TableName overrides the default table name.
func (CarrierEvent) TableName() string {
	return "carrier_events"
}

// BeforeCreate hook to generate UUID if not set.
func (e *CarrierEvent) BeforeCreate(tx *gorm.DB) error {
	if e.ID == uuid.Nil {
		e.ID = uuid.Must(uuid.NewV7())
	}
	return nil
}
