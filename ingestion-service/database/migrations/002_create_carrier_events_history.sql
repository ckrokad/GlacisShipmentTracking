-- +goose Up
-- +goose StatementBegin

CREATE TABLE carrier_events_history (LIKE carrier_events INCLUDING ALL);

-- +goose StatementEnd

-- +goose Down
DROP TABLE IF EXISTS carrier_events_history;
