#!/bin/sh
set -e

echo "Running database migrations..."
goose -dir ./database/migrations postgres "$DATABASE_URL" up

echo "Starting ingestion service..."
exec ./server
