package webhook

import (
	"gorm.io/gorm"

	"github.com/chintanrokad/glacis-ingestion-service/queue"
)

// Repository handles database operations for carrier events.
type Repository struct {
	db *gorm.DB
}

// Service contains the core business logic for webhook processing.
type Service struct {
	repo        *Repository
	redisClient *queue.RedisClient
}

// Handler handles HTTP requests for the webhook endpoint.
type Handler struct {
	service *Service
}

// NewRepository creates a new Repository.
func NewRepository(db *gorm.DB) *Repository {
	return &Repository{db: db}
}

// NewService creates a new Service.
func NewService(repo *Repository, redisClient *queue.RedisClient) *Service {
	return &Service{
		repo:        repo,
		redisClient: redisClient,
	}
}

// NewHandler creates a new Handler.
func NewHandler(service *Service) *Handler {
	return &Handler{service: service}
}
