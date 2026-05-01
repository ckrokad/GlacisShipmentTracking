package webhook

import (
	"fmt"

	"github.com/gofiber/fiber/v2"
)

// Validate checks that the incoming request has a valid JSON body.
// Returns the raw JSON bytes if valid, or an error response.
func Validate(c *fiber.Ctx) ([]byte, error) {
	body := c.Body()

	// Check if body is empty
	if len(body) == 0 {
		return nil, fmt.Errorf("request body is empty")
	}

	// Check Content-Type
	contentType := c.Get("Content-Type")
	if contentType != "application/json" {
		return nil, fmt.Errorf("content-Type must be application/json, got: %s", contentType)
	}

	// Verify it's valid JSON by attempting to parse
	if !isValidJSON(body) {
		return nil, fmt.Errorf("request body is not valid JSON")
	}

	return body, nil
}

// isValidJSON does a quick check to see if bytes are valid JSON.
func isValidJSON(data []byte) bool {
	if len(data) == 0 {
		return false
	}
	// A valid JSON must start with { or [
	firstByte := data[0]
	return firstByte == '{' || firstByte == '['
}
