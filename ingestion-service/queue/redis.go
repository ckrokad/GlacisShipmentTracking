package queue

import (
	"context"
	"log"

	"github.com/redis/go-redis/v9"
)

// RedisClient wraps the Redis client for stream operations.
type RedisClient struct {
	client     *redis.Client
	streamName string
}

// NewRedisClient creates a new Redis client connected to the given URL.
func NewRedisClient(redisURL, streamName string) *RedisClient {
	client := redis.NewClient(&redis.Options{
		Addr: redisURL,
	})

	// Verify connection
	ctx := context.Background()
	if err := client.Ping(ctx).Err(); err != nil {
		log.Fatalf("Failed to connect to Redis: %v", err)
	}

	log.Printf("Redis connected successfully (stream: %s)", streamName)
	return &RedisClient{
		client:     client,
		streamName: streamName,
	}
}

// PublishEvent adds an event ID to the Redis Stream for async processing.
func (r *RedisClient) PublishEvent(ctx context.Context, eventID string) error {
	result := r.client.XAdd(ctx, &redis.XAddArgs{
		Stream: r.streamName,
		Values: map[string]interface{}{
			"event_id": eventID,
		},
	})

	if result.Err() != nil {
		log.Printf("Failed to publish event %s to Redis stream: %v", eventID, result.Err())
		return result.Err()
	}

	log.Printf("Published event %s to stream %s (message ID: %s)", eventID, r.streamName, result.Val())
	return nil
}

// Close gracefully closes the Redis connection.
func (r *RedisClient) Close() error {
	return r.client.Close()
}
