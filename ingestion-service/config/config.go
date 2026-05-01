package config

import (
	"os"
)

// Config holds all configuration for the ingestion service.
type Config struct {
	AppPort        string
	DatabaseURL    string
	RedisURL       string
	RedisStreamName string
}

// Load reads configuration from environment variables with sensible defaults.
func Load() *Config {
	return &Config{
		AppPort:         getEnv("APP_PORT", "8080"),
		DatabaseURL:     getEnv("DATABASE_URL", "postgres://glacis:glacis@localhost:5432/glacis?sslmode=disable"),
		RedisURL:        getEnv("REDIS_URL", "localhost:6379"),
		RedisStreamName: getEnv("REDIS_STREAM_NAME", "webhook_events"),
	}
}

func getEnv(key, fallback string) string {
	if value, ok := os.LookupEnv(key); ok {
		return value
	}
	return fallback
}
