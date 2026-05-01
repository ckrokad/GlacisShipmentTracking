package main

import (
	"fmt"
	"log"

	"github.com/gofiber/fiber/v2"
	"github.com/gofiber/fiber/v2/middleware/recover"

	"github.com/chintanrokad/glacis-ingestion-service/api/v1/webhook"
	"github.com/chintanrokad/glacis-ingestion-service/config"
	"github.com/chintanrokad/glacis-ingestion-service/database"
	"github.com/chintanrokad/glacis-ingestion-service/queue"
)

func main() {
	// Load configuration
	cfg := config.Load()

	// Initialize database connection
	db := database.Connect(cfg.DatabaseURL)

	// Initialize Redis client
	redisClient := queue.NewRedisClient(cfg.RedisURL, cfg.RedisStreamName)
	defer redisClient.Close()

	// Initialize dependency chain: Repository → Service → Handler
	repo := webhook.NewRepository(db)
	service := webhook.NewService(repo, redisClient)
	handler := webhook.NewHandler(service)

	// Create Fiber app
	app := fiber.New(fiber.Config{
		AppName:      "Glacis Ingestion Service",
		BodyLimit:    1 * 1024 * 1024, // 1MB max payload
		ServerHeader: "Glacis",
	})

	// Panic recovery middleware
	app.Use(recover.New())

	// Setup routes
	SetupRoutes(app, handler)

	// Start server
	addr := fmt.Sprintf(":%s", cfg.AppPort)
	log.Printf("Ingestion service starting on %s", addr)
	if err := app.Listen(addr); err != nil {
		log.Fatalf("Failed to start server: %v", err)
	}
}
