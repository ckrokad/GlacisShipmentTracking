-- +goose Up
-- +goose StatementBegin

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE carrier_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vendor_name     VARCHAR(255),
    event_hash      VARCHAR(64) NOT NULL,
    vendor_event_id VARCHAR(255),
    event_data      JSONB NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'queued',
    classification  VARCHAR(20),
    error_message   TEXT,
    retry_count     INT DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_event_hash UNIQUE (event_hash)
);

CREATE INDEX idx_carrier_events_status ON carrier_events(status);
CREATE INDEX idx_carrier_events_created_at ON carrier_events(created_at);
CREATE INDEX idx_carrier_events_classification ON carrier_events(classification);

-- +goose StatementEnd

-- +goose Down
DROP TABLE IF EXISTS carrier_events;
