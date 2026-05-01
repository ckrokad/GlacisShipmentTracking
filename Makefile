.PHONY: up down build logs restart test migrate

# Start all services
up:
	docker-compose up --build -d

# Stop all services
down:
	docker-compose down

# Rebuild and restart
restart:
	docker-compose down && docker-compose up --build -d

# View logs
logs:
	docker-compose logs -f

# View specific service logs
logs-ingestion:
	docker-compose logs -f ingestion-service

logs-processor:
	docker-compose logs -f processor-service

# Run Go tests
test-go:
	cd ingestion-service && go test ./... -v

# Run Python tests
test-python:
	cd processor-service && python -m pytest tests/ -v

# Run all tests
test: test-go test-python

# Run test fixtures against running services
test-e2e:
	./test-fixtures/test_runner.sh

# Database shell
db-shell:
	docker-compose exec postgres psql -U glacis -d glacis

# Redis CLI
redis-cli:
	docker-compose exec redis redis-cli

# Clean everything (including volumes)
clean:
	docker-compose down -v
