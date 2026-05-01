#!/bin/bash
set -e

INGESTION_URL="${INGESTION_URL:-http://localhost:8080}"
PROCESSOR_URL="${PROCESSOR_URL:-http://localhost:8081}"
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "============================================="
echo "  Glacis Webhook Ingestion - E2E Test Suite  "
echo "============================================="
echo ""

# Read test payloads
PAYLOADS_FILE="$(dirname "$0")/sample_payloads.json"

if [ ! -f "$PAYLOADS_FILE" ]; then
    echo -e "${RED}Error: sample_payloads.json not found${NC}"
    exit 1
fi

TOTAL=$(jq length "$PAYLOADS_FILE")
echo -e "${YELLOW}Sending $TOTAL webhook payloads...${NC}"
echo ""

# Send each payload
for i in $(seq 0 $((TOTAL - 1))); do
    NAME=$(jq -r ".[$i].name" "$PAYLOADS_FILE")
    PAYLOAD=$(jq -c ".[$i].payload" "$PAYLOADS_FILE")

    echo -n "  [$((i+1))/$TOTAL] $NAME ... "
    
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" \
        -X POST "$INGESTION_URL/api/v1/webhook" \
        -H "Content-Type: application/json" \
        -d "$PAYLOAD")

    if [ "$HTTP_CODE" = "200" ] || [ "$HTTP_CODE" = "201" ]; then
        echo -e "${GREEN}✓ ($HTTP_CODE)${NC}"
    else
        echo -e "${RED}✗ (HTTP $HTTP_CODE)${NC}"
    fi
done

# Test duplicate - send first payload again
echo ""
echo -e "${YELLOW}Testing idempotency (sending duplicate payload)...${NC}"
DUPLICATE_PAYLOAD=$(jq -c ".[0].payload" "$PAYLOADS_FILE")
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" \
    -X POST "$INGESTION_URL/api/v1/webhook" \
    -H "Content-Type: application/json" \
    -d "$DUPLICATE_PAYLOAD")
echo -e "  Duplicate response: ${GREEN}$HTTP_CODE (expected 200 - already received)${NC}"

# Wait for processing
echo ""
echo -e "${YELLOW}Waiting 30 seconds for LLM processing...${NC}"
sleep 30

# Query results
echo ""
echo "============================================="
echo "  Querying Processed Results                 "
echo "============================================="
echo ""

echo -e "${YELLOW}Shipments:${NC}"
curl -s "$PROCESSOR_URL/api/v1/shipments" | jq .

echo ""
echo -e "${YELLOW}Invoices:${NC}"
curl -s "$PROCESSOR_URL/api/v1/invoices" | jq .

echo ""
echo -e "${GREEN}Test suite complete!${NC}"
