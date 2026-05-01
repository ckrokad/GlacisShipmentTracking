package middleware

import (
	"github.com/gofiber/fiber/v2"
	"github.com/google/uuid"
)

// RequestID generates a unique request ID for each incoming request.
// This ID is used for tracing a webhook through both services.
func RequestID() fiber.Handler {
	return func(c *fiber.Ctx) error {
		// Use existing X-Request-ID if provided, otherwise generate one
		requestID := c.Get("X-Request-ID")
		if requestID == "" {
			requestID = uuid.New().String()
		}

		// Set it in the response header for traceability
		c.Set("X-Request-ID", requestID)

		// Store in locals for downstream handlers
		c.Locals("requestID", requestID)

		return c.Next()
	}
}
