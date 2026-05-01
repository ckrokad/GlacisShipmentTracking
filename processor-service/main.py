import asyncio
import logging
import threading
import signal

import uvicorn
from fastapi import FastAPI

from app.config import settings
from app.routes.health import router as health_router
from app.routes.query import router as query_router
from app.worker.consumer import RedisStreamConsumer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Glacis Processor Service",
    description="Processes webhook events using LLM classification and normalization",
    version="1.0.0",
)

# Register routes
app.include_router(health_router)
app.include_router(query_router)

# Global consumer reference for graceful shutdown
consumer: RedisStreamConsumer = None


async def start_consumer():
    """Start the Redis Stream consumer in the background."""
    global consumer
    consumer = RedisStreamConsumer()
    await consumer.start()


def run_consumer_in_thread():
    """Run the async consumer in a separate thread with its own event loop."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(start_consumer())
    except Exception as e:
        logger.error(f"Consumer thread error: {e}", exc_info=True)
    finally:
        loop.close()


@app.on_event("startup")
async def startup_event():
    """Start the consumer worker when the FastAPI app starts."""
    logger.info("Starting processor service...")
    consumer_thread = threading.Thread(target=run_consumer_in_thread, daemon=True)
    consumer_thread.start()
    logger.info("Consumer worker started in background thread")


@app.on_event("shutdown")
async def shutdown_event():
    """Gracefully stop the consumer on shutdown."""
    global consumer
    if consumer:
        await consumer.stop()
        logger.info("Consumer stopped gracefully")


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.app_port,
        reload=False,
        log_level="info",
    )
