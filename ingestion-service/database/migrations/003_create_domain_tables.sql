-- +goose Up
-- +goose StatementBegin

-- Lookup tables
CREATE TABLE ports (
    id      SERIAL PRIMARY KEY,
    name    VARCHAR(255) NOT NULL,
    code    VARCHAR(10) NOT NULL UNIQUE
);

CREATE TABLE carriers (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(255) NOT NULL,
    scac_code   VARCHAR(10) UNIQUE
);

-- Shipment domain
CREATE TABLE shipments (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    carrier_id          INT REFERENCES carriers(id),
    current_status      VARCHAR(30) NOT NULL DEFAULT 'PICKED_UP',
    origin_port_id      INT REFERENCES ports(id),
    discharge_port_id   INT REFERENCES ports(id),
    consignee           VARCHAR(255),
    vessel_info         JSONB,
    shipper_ref         VARCHAR(255),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE shipment_containers (
    id                  BIGSERIAL PRIMARY KEY,
    shipment_id         UUID REFERENCES shipments(id) ON DELETE CASCADE,
    container_number    VARCHAR(20) NOT NULL,
    UNIQUE(shipment_id, container_number)
);

CREATE TABLE shipment_docs (
    id          BIGSERIAL PRIMARY KEY,
    shipment_id UUID REFERENCES shipments(id) ON DELETE CASCADE,
    doc_type    VARCHAR(10) NOT NULL,
    doc_number  VARCHAR(50) NOT NULL,
    UNIQUE(doc_type, doc_number)
);

CREATE INDEX idx_shipment_docs_lookup ON shipment_docs(doc_type, doc_number);

CREATE TABLE shipment_milestones (
    id                  BIGSERIAL PRIMARY KEY,
    shipment_id         UUID REFERENCES shipments(id) ON DELETE CASCADE,
    raw_event_id        UUID REFERENCES carrier_events(id),
    canonical_status    VARCHAR(30) NOT NULL,
    external_status     TEXT NOT NULL,
    milestone_timestamp TIMESTAMPTZ NOT NULL,
    port_id             INT REFERENCES ports(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_shipment_milestones_shipment ON shipment_milestones(shipment_id);

-- Invoice domain
CREATE TABLE invoices (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vendor_doc_ref      VARCHAR(100) NOT NULL UNIQUE,
    carrier_id          INT REFERENCES carriers(id),
    linked_bl           VARCHAR(50),
    current_status      VARCHAR(20) NOT NULL DEFAULT 'ISSUED',
    currency            VARCHAR(10),
    total_amount        DECIMAL(15,2),
    remitter            VARCHAR(255),
    due_at              TIMESTAMPTZ,
    memo                TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE invoice_line_items (
    id          BIGSERIAL PRIMARY KEY,
    invoice_id  UUID REFERENCES invoices(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    amount      DECIMAL(15,2) NOT NULL,
    currency    VARCHAR(10)
);

CREATE TABLE invoice_milestones (
    id                  BIGSERIAL PRIMARY KEY,
    invoice_id          UUID REFERENCES invoices(id) ON DELETE CASCADE,
    raw_event_id        UUID REFERENCES carrier_events(id),
    canonical_status    VARCHAR(20) NOT NULL,
    external_status     TEXT NOT NULL,
    milestone_timestamp TIMESTAMPTZ NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_invoice_milestones_invoice ON invoice_milestones(invoice_id);

-- Unclassified events
CREATE TABLE unclassified_events (
    id              BIGSERIAL PRIMARY KEY,
    raw_event_id    UUID REFERENCES carrier_events(id),
    event_data      JSONB NOT NULL,
    reason          TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- +goose StatementEnd

-- +goose Down
DROP TABLE IF EXISTS unclassified_events;
DROP TABLE IF EXISTS invoice_milestones;
DROP TABLE IF EXISTS invoice_line_items;
DROP TABLE IF EXISTS invoices;
DROP TABLE IF EXISTS shipment_milestones;
DROP TABLE IF EXISTS shipment_docs;
DROP TABLE IF EXISTS shipment_containers;
DROP TABLE IF EXISTS shipments;
DROP TABLE IF EXISTS carriers;
DROP TABLE IF EXISTS ports;
