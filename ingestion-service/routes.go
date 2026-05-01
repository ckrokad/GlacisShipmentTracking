package main

import (
	"github.com/gofiber/fiber/v2"

	"github.com/chintanrokad/glacis-ingestion-service/api/v1/webhook"
	mw "github.com/chintanrokad/glacis-ingestion-service/middleware"
)

// SetupRoutes configures all HTTP routes for the ingestion service.
func SetupRoutes(app *fiber.App, handler *webhook.Handler) {
	// Global middleware
	app.Use(mw.RequestID())
	app.Use(mw.Logger())

	// Health check
	app.Get("/health", handler.HandleHealth)

	// API v1
	v1 := app.Group("/api/v1")
	{
		v1.Post("/webhook", handler.HandleWebhook)
	}
}
