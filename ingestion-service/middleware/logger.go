package middleware

import (
	"log"
	"time"

	"github.com/gofiber/fiber/v2"
)

// Logger returns a middleware that logs request details.
func Logger() fiber.Handler {
	return func(c *fiber.Ctx) error {
		start := time.Now()

		// Process request
		err := c.Next()

		// Log after response
		duration := time.Since(start)
		log.Printf("[%s] %s %s - %d (%s)",
			c.Get("X-Request-ID", "-"),
			c.Method(),
			c.Path(),
			c.Response().StatusCode(),
			duration,
		)

		return err
	}
}
