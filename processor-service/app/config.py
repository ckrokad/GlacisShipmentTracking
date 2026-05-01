from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    Critical settings (database, redis, ollama) have no defaults —
    the app will fail fast on startup if they are not set.
    """

    # Server
    app_port: int = 8081

    # Database (required — no default)
    database_url: str

    # Redis (required — no default)
    redis_url: str
    redis_stream_name: str = "webhook_events"
    redis_consumer_group: str = "processor_group"
    redis_consumer_name: str = "processor_1"
    redis_dlq_stream: str = "webhook_events_dlq"

    # LLM (required — no default)
    ollama_url: str
    llm_model: str = "llama3.1:8b"
    llm_max_retries: int = 3

    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
