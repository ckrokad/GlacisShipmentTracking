package webhook

import (
	"log"

	"github.com/gofiber/fiber/v2"
)

// HandleWebhook processes incoming vendor webhook payloads.
// POST /api/v1/webhook
//
// Flow:
//  1. Validate the request (Content-Type, non-empty body, valid JSON)
//  2. Delegate to service layer (canonicalize, hash, dedup, store, publish)
//  3. Return 200 OK (idempotent — safe to retry)
func (h *Handler) HandleWebhook(c *fiber.Ctx) error {
	requestID, _ := c.Locals("requestID").(string)

	// Step 1: Validate request
	rawPayload, err := Validate(c)
	if err != nil {
		log.Printf("[%s] Validation failed: %v", requestID, err)
		return c.Status(fiber.StatusBadRequest).JSON(fiber.Map{
			"error":      err.Error(),
			"request_id": requestID,
		})
	}

	// Step 2: Process the webhook
	event, isDuplicate, err := h.service.ProcessWebhook(c.Context(), rawPayload)
	if err != nil {
		log.Printf("[%s] Processing failed: %v", requestID, err)
		return c.Status(fiber.StatusInternalServerError).JSON(fiber.Map{
			"error":      "Internal server error",
			"request_id": requestID,
		})
	}

	// Step 3: Return success response
	if isDuplicate {
		log.Printf("[%s] Duplicate webhook received (hash: %s)", requestID, event.EventHash)
		return c.Status(fiber.StatusOK).JSON(fiber.Map{
			"status":     "already_received",
			"message":    "This event has already been processed",
			"event_hash": event.EventHash,
			"request_id": requestID,
		})
	}

	log.Printf("[%s] Webhook ingested successfully (id: %s)", requestID, event.ID)
	return c.Status(fiber.StatusOK).JSON(fiber.Map{
		"status":     "accepted",
		"message":    "Event queued for processing",
		"event_id":   event.ID,
		"event_hash": event.EventHash,
		"request_id": requestID,
	})
}

// HandleHealth returns the health status of the ingestion service.
// GET /health
func (h *Handler) HandleHealth(c *fiber.Ctx) error {
	return c.Status(fiber.StatusOK).JSON(fiber.Map{
		"status":  "healthy",
		"service": "ingestion-service",
	})
}
