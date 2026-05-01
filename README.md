# Glacis AI Webhook Ingestion Service

An event-driven microservice architecture that ingests arbitrary vendor webhook payloads, classifies and normalizes them using LLMs, and persists structured data with full idempotency and out-of-order handling.

---

## Architecture Overview

```mermaid
graph LR
    V[Vendor Webhooks] -->|POST /api/v1/webhook| GS[Go Ingestion Service<br/>:8080]
    GS -->|INSERT raw payload| PG[(PostgreSQL)]
    GS -->|PUBLISH event_id| RS[(Redis Streams)]
    RS -->|CONSUME| PS[Python Processor Service<br/>:8081]
    PS -->|READ raw payload| PG
    PS -->|Call 1: Classify| OL[Ollama LLM<br/>llama3.1:8b]
    PS -->|Call 2: Normalize| OL
    PS -->|WRITE normalized data| PG
    PS -->|Failed after retries| DLQ[Dead Letter Queue<br/>Redis Stream]
```

### Why Two Services?

I split this into **Go (ingestion)** and **Python (processing)** deliberately:

- **Go ingestion service** — Vendors expect sub-second webhook ACKs. Go's Fiber framework gives us <100ms responses. The ingestion service does zero AI work — it validates, deduplicates, stores the raw payload, and publishes to a queue. This means vendor webhook calls never block on LLM inference.
- **Python processor service** — Python has the best LLM ecosystem (httpx, pydantic, etc.). LLM calls take 5-30 seconds, so they happen asynchronously via Redis Streams. If the LLM is slow, the ingestion endpoint is unaffected.

### Components

| Component             | Technology                       | Responsibility                                                                 |
| --------------------- | -------------------------------- | ------------------------------------------------------------------------------ |
| **Ingestion Service** | Go 1.22, Fiber, GORM             | Accept webhooks, dedup via SHA-256 hash, store raw payload, publish to queue   |
| **Processor Service** | Python 3.12, FastAPI, SQLAlchemy | Consume queue, LLM classify/normalize, entity matching, state machine, persist |
| **Database**          | PostgreSQL 16                    | Shared instance — ingestion tables + normalized domain tables                  |
| **Message Queue**     | Redis 7 (Streams)                | Async event delivery with consumer groups + Dead Letter Queue                  |
| **LLM**               | Ollama (llama3.1:8b)             | Event classification + data normalization                                      |

### Request Flow

```
Vendor POST → Go Service → Canonicalize JSON → SHA-256 Hash
  → INSERT ON CONFLICT DO NOTHING (dedup at DB level)
  → XADD to Redis Stream → Return 200 OK (<100ms)

Redis Stream → Python Consumer → Fetch raw payload
  → LLM Call 1: Classify (shipment/invoice/unclassified)
  → LLM Call 2: Normalize (extract structured fields)
  → Pydantic Validation → Entity Matching (BL + container)
  → State Machine (forward-only transitions)
  → Persist to domain tables → ACK message
```

---

## My Thought Process & Design Decisions

### Why These Specific Trade-offs?

| Decision                                               | Chose | Production Alternative | My Reasoning                                                                                                                                                                                                                                                                      |
| ------------------------------------------------------ | ----- | ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Two services (Go + Python)**                         | ✅    | Same                   | Go for sub-second webhook ACKs; Python for LLM ecosystem. Each service is optimized for its job.                                                                                                                                                                                  |
| **Shared PostgreSQL**                                  | ✅    | Database per service   | Time constraint — shared DB eliminates cross-service API calls and simplifies Docker setup. In production, I'd use database-per-service with event-driven sync to maintain bounded contexts.                                                                                      |
| **Redis Streams**                                      | ✅    | Apache Kafka           | For production I'd use Kafka (best for high-throughput event processing with durability, partitioning, and replay). But within the 3-hour constraint, Redis Streams gives me consumer groups, DLQ support, and is trivial to set up in Docker — no ZooKeeper, no schema registry. |
| **Ollama local LLM**                                   | ✅    | GPT-4o-mini + GPT-4o   | Reviewer can `docker-compose up` and test everything without API keys. In production, I'd use GPT-4o-mini for classification (cheap, fast) and GPT-4o for normalization (accuracy-critical), potentially with a fine-tuned classification model.                                  |
| **Two LLM calls**                                      | ✅    | Single call            | Classification and normalization are fundamentally different tasks. Separate calls mean simpler prompts, easier debugging, and I can swap models per task (e.g., smaller model for classification).                                                                               |
| **UUIDv7 primary keys**                                | ✅    | UUIDv4                 | UUIDv7 is time-ordered — sorting by ID gives chronological order for free, and B-tree indexes perform 2-3x better because inserts are sequential instead of random page splits.                                                                                                   |
| **BIGSERIAL for child tables**                         | ✅    | SERIAL                 | Milestones and line items are high-volume (every webhook = a row). SERIAL maxes at 2.1 billion. For a system processing millions of webhooks, BIGSERIAL is the safe production choice. Lookup tables (ports, carriers) keep SERIAL — they'll never exceed thousands of rows.      |
| **Event hash dedup**                                   | ✅    | Vendor ID only         | Some vendors don't provide stable event IDs. Hashing the entire canonicalized JSON body is a universal fallback. If a vendor changes timestamps, the data is already stored and won't be overridden.                                                                              |
| **Env-based config (no defaults for critical values)** | ✅    | Config file            | Critical settings (DB URL, Redis URL, Ollama URL) have no defaults — the app fails fast on startup with a clear error if they're missing. This prevents silent misconnections in production.                                                                                      |

---

## Key Technical Challenges

### 1. Idempotency (Duplicate Webhooks)

**Problem:** Vendors frequently fire the same payload multiple times (retries, network issues).

**My approach — hash the entire JSON body:**

1. **Canonicalize JSON** — sort keys recursively, strip whitespace → produces a deterministic representation regardless of the key order the vendor sends
2. **SHA-256 hash** — compute hash of canonical JSON
3. **DB constraint** — `UNIQUE(event_hash)` + `INSERT ... ON CONFLICT DO NOTHING`
4. **Vendor event ID extraction** — extract vendor-specific IDs (`event_msg_id`, `event_id`, `doc_ref+kind`) as supplementary identification

**Why hash instead of vendor event ID?** Not all vendors provide stable event IDs. The hash is universal. If a vendor re-sends with a changed timestamp, it'll be a new hash and new record — but the data from the original event is already stored and the state machine prevents regression.

**Why ON CONFLICT at the DB level?** Zero race conditions under concurrent webhook delivery. No application-level locks needed.

### 2. Out-of-Order Events (State Machine)

**Problem:** Events arrive out of chronological order. Example: `IN_TRANSIT` (April 21) arrives before `PICKED_UP` (April 19).

**My approach — ordinal-based forward-only state transitions:**

```
Shipment: PICKED_UP(1) → IN_TRANSIT(2) → OUT_FOR_DELIVERY(3) → DELIVERED(4)
Invoice:  ISSUED(1) → PAID(2) / VOIDED(2) → REFUNDED(3)
```

**Key design rules:**

- Every milestone is **always recorded** (append-only log in `shipment_milestones` / `invoice_milestones`) — we never lose data
- `current_status` on the entity **only updates if `new_ordinal > current_ordinal`** — late-arriving events are stored for audit but don't regress the state
- Invoice state machine has **branching paths** (ISSUED → PAID or VOIDED) — REFUNDED can only follow PAID, never VOIDED (caught this as a bug in unit tests!)

### 3. Entity Matching (Resolution)

**Problem:** Multiple webhooks must be linked to the same shipment. How do we know two events are for the same shipment?

**My approach — BL number as the primary matching key:**

- **Can't rely on container number alone** — containers are reusable assets. Container MSKU7748112 might be used for Shipment A today and Shipment B next month.
- **BL (Bill of Lading) + container number** — BL numbers are unique per shipment. We match on `doc_type + doc_number` (MBL/HBL), with container number as a secondary identifier.
- **Invoices** — Matched by `vendor_doc_ref` (unique per invoice document). `linked_bl` connects an invoice to a shipment if needed.

### 4. Event Traceability

I added a `classification` field on `carrier_events` so you can see the LLM's classification decision for each raw event. Combined with `status` (queued → processing → success/failed), this gives full operational visibility into the pipeline.

---

## Error Handling Strategy

| Failure Scenario                     | My Strategy                                           | Reasoning                                                                             |
| ------------------------------------ | ----------------------------------------------------- | ------------------------------------------------------------------------------------- |
| **DB down during ingestion**         | Return 5xx → vendor retries automatically             | Standard webhook behavior. No in-memory buffering — can't risk data loss on crash.    |
| **Redis down during ingestion**      | Event saved to DB with `status='queued'`              | Data is safe. A recovery worker can scan orphaned `queued` events and re-publish.     |
| **LLM returns invalid JSON**         | Retry up to 3 times with Ollama JSON mode             | Ollama's `format: "json"` mode usually works; retries catch transient issues.         |
| **LLM returns invalid schema**       | Pydantic validation fails → retry → DLQ               | If it fails 3 times, it's likely a prompt problem that needs human intervention.      |
| **DB write fails during processing** | Mark as `failed` → DLQ for human intervention         | If classification succeeded but DB insert fails, it's likely our schema/prompt issue. |
| **Processor crashes mid-processing** | Redis consumer group auto-redelivers unACKed messages | No manual intervention needed for transient crashes.                                  |

---

## API Endpoints

### Ingestion Service (Go — port 8080)

| Method | Endpoint          | Description                   |
| ------ | ----------------- | ----------------------------- |
| `POST` | `/api/v1/webhook` | Accept vendor webhook payload |
| `GET`  | `/health`         | Health check                  |

### Processor Service (Python — port 8081)

| Method | Endpoint                                 | Pagination | Description                                  |
| ------ | ---------------------------------------- | ---------- | -------------------------------------------- |
| `GET`  | `/api/v1/shipments?limit=20&offset=0`    | ✅         | List all processed shipments with milestones |
| `GET`  | `/api/v1/shipments/{id}`                 | —          | Get specific shipment by ID                  |
| `GET`  | `/api/v1/invoices?limit=20&offset=0`     | ✅         | List all processed invoices with milestones  |
| `GET`  | `/api/v1/invoices/{id}`                  | —          | Get specific invoice by ID                   |
| `GET`  | `/api/v1/unclassified?limit=20&offset=0` | ✅         | List all unclassified events                 |
| `GET`  | `/health`                                | —          | Health check                                 |

All list endpoints return paginated responses:

```json
{
  "data": [...],
  "total": 42,
  "limit": 20,
  "offset": 0
}
```

---

## Database Schema

### Ingestion Layer (Go service writes)

- `carrier_events` — Raw webhook storage with dedup hash, processing status, classification status, error message
- `carrier_events_history` — Archive for processed events (keeps hot table small for query performance)

### Domain Layer (Python service writes)

- `ports`, `carriers` — Lookup tables (find-or-create pattern)
- `shipments` — Core entity with `current_status` (state machine driven)
- `shipment_containers`, `shipment_docs` — Related shipment data
- `shipment_milestones` — Append-only event log (never deleted, even for out-of-order events)
- `invoices` — Core entity with `current_status` (state machine driven)
- `invoice_line_items`, `invoice_milestones` — Related invoice data
- `unclassified_events` — Events that don't fit shipment/invoice (with reason for visibility)

---

## How to Run

### Prerequisites

- Docker & Docker Compose
- ~8GB RAM (for Ollama LLM model)

### Quick Start

```bash
# Clone the repository
git clone https://github.com/chintanrokad/GlacisShipmentTracking.git
cd GlacisShipmentTracking

# Start all services (Postgres, Redis, Ollama, Go, Python)
make up
# or: docker-compose up --build -d

# Wait for Ollama to pull the model (~3-5 min on first run)
docker-compose logs -f ollama-init

# Verify services are healthy
curl http://localhost:8080/health   # Ingestion service
curl http://localhost:8081/health   # Processor service
```

### Stop

```bash
make down
# or: docker-compose down

# Clean everything including data
make clean
```

---

## How to Test

### 1. Run the E2E Test Suite

```bash
# Send all sample payloads and verify results
./test-fixtures/test_runner.sh
```

This script:

- Sends all 6 assignment sample payloads to the ingestion endpoint
- Tests idempotency by resending a duplicate payload
- Waits for LLM processing
- Queries the processed shipments, invoices, and unclassified events

### 2. Manual Testing with curl

```bash
# Send a Maersk shipment event (IN_TRANSIT)
curl -X POST http://localhost:8080/api/v1/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "carrier_scac": "MAEU",
    "event_msg_id": "MAEU-EVT-2026-04-22-0001",
    "transport_doc": {"type": "MBL", "number": "MAEU240498712"},
    "container": "MSKU7748112",
    "milestone": "Loaded onboard and sailed",
    "milestone_at": "2026-04-21T22:47:00+08:00",
    "port": {"code": "CNSHA", "name": "Shanghai"}
  }'

# Send the same MBL's earlier event (PICKED_UP - out of order!)
curl -X POST http://localhost:8080/api/v1/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "carrier_scac": "MAEU",
    "event_msg_id": "MAEU-EVT-2026-04-19-0042",
    "transport_doc": {"type": "MBL", "number": "MAEU240498712"},
    "container": "MSKU7748112",
    "milestone": "Empty container released to shipper",
    "milestone_at": "2026-04-19T11:15:00+08:00",
    "port": {"code": "CNSHA", "name": "Shanghai"}
  }'

# Check results — current_status should be IN_TRANSIT (not regressed to PICKED_UP)
curl "http://localhost:8081/api/v1/shipments?limit=10" | jq .
curl "http://localhost:8081/api/v1/invoices?limit=10" | jq .
curl "http://localhost:8081/api/v1/unclassified?limit=10" | jq .
```

### 3. Run Unit Tests

```bash
# Python tests (state machine, dedup, schema validation)
cd processor-service
PYTHONPATH=. python3 -m pytest tests/ -v

# Go tests
cd ingestion-service
go test ./... -v
```

### Expected Test Results

| Test Suite              | Tests  | Coverage                                                             |
| ----------------------- | ------ | -------------------------------------------------------------------- |
| `test_state_machine.py` | 16     | Forward/backward transitions, terminal states, cross-branch blocking |
| `test_schemas.py`       | 12     | LLM output validation, required fields, confidence bounds            |
| `test_dedup.py`         | 9      | JSON canonicalization, hash determinism, key reordering              |
| **Total**               | **37** | All passing ✅                                                       |

---

## Project Structure

```
GlacisShipmentTracking/
├── README.md
├── docker-compose.yml
├── Makefile
├── .env.example
│
├── ingestion-service/           # Go — webhook ingestion
│   ├── main.go                  # Entry point
│   ├── routes.go                # Route registration
│   ├── config/                  # Env-based configuration
│   ├── database/                # Connection + GORM models + migrations
│   ├── middleware/              # Logging + Request-ID
│   ├── queue/                   # Redis Streams publisher
│   └── api/v1/webhook/          # Handler → Service → Repository
│
├── processor-service/           # Python — LLM processing
│   ├── main.py                  # Entry point (FastAPI + consumer worker)
│   ├── app/config.py            # Pydantic BaseSettings (no defaults for critical values)
│   ├── app/llm/                 # Ollama client, classifier, normalizer
│   ├── app/prompts/             # Few-shot prompt templates
│   ├── app/models/              # SQLAlchemy + Pydantic schemas
│   ├── app/services/            # State machine, shipment/invoice logic
│   ├── app/repositories/        # DB operations (paginated queries)
│   ├── app/worker/              # Redis consumer + event processor
│   ├── app/routes/              # Health + query endpoints (with pagination)
│   └── tests/                   # Unit tests (37 tests)
│
└── test-fixtures/               # E2E test payloads + runner script
```

---

## What I'd Do With More Time

### Infrastructure

- **Database per service** — proper bounded contexts with event-driven sync between services
- **Apache Kafka** — replace Redis Streams for durability, replay capability, and partitioning at scale
- **Kubernetes** — container orchestration with horizontal pod autoscaling based on queue depth
- **Monitoring** — Prometheus metrics + Grafana dashboards + PagerDuty alerting

### Reliability

- **Circuit breaker** — for Ollama API calls (prevent cascade failures when LLM is overloaded)
- **Rate limiting** — on webhook endpoint (protect against DoS / misbehaving vendors)
- **Webhook signature verification** — per-vendor HMAC validation to prevent spoofed events
- **Structured logging** — JSON logs with correlation IDs for distributed tracing (ELK stack)

### AI / LLM

- **Fine-tuned classification model** — train on historical webhook data for higher accuracy and faster inference
- **Prompt versioning** — track prompt changes and their impact on classification accuracy over time
- **Confidence thresholds** — route low-confidence classifications to human review queue
- **A/B testing** — compare LLM models on classification accuracy with production traffic

### Operational

- **Admin dashboard** — manage DLQ entries, retry failed events, monitor processing metrics
- **Data pipeline** — move `carrier_events_history` to cold storage (S3/GCS) periodically
- **Integration tests** — full pipeline tests with Docker Compose test environment
- **Load testing** — benchmark with k6 or Locust for throughput characterization
