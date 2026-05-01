import asyncio
import logging

import redis.asyncio as aioredis

from app.config import settings
from app.worker.processor import EventProcessor

logger = logging.getLogger(__name__)


class RedisStreamConsumer:
    """
    Consumes events from a Redis Stream using consumer groups.

    Features:
    - Consumer group for horizontal scaling
    - Automatic ACK on success
    - Dead Letter Queue (DLQ) on repeated failures
    - Graceful shutdown support
    """

    def __init__(self):
        self.redis = aioredis.from_url(settings.redis_url, decode_responses=True)
        self.stream = settings.redis_stream_name
        self.group = settings.redis_consumer_group
        self.consumer = settings.redis_consumer_name
        self.dlq_stream = settings.redis_dlq_stream
        self.processor = EventProcessor()
        self.running = False

    async def setup(self) -> None:
        """Create the consumer group if it doesn't exist."""
        try:
            await self.redis.xgroup_create(
                self.stream, self.group, id="0", mkstream=True
            )
            logger.info(f"Created consumer group '{self.group}' on stream '{self.stream}'")
        except aioredis.ResponseError as e:
            if "BUSYGROUP" in str(e):
                logger.info(f"Consumer group '{self.group}' already exists")
            else:
                raise

    async def start(self) -> None:
        """Start consuming events from the Redis Stream."""
        await self.setup()
        self.running = True

        logger.info(
            f"Consumer '{self.consumer}' started on group '{self.group}', "
            f"stream '{self.stream}'"
        )

        while self.running:
            try:
                # Read new messages from the stream
                messages = await self.redis.xreadgroup(
                    groupname=self.group,
                    consumername=self.consumer,
                    streams={self.stream: ">"},  # ">" = only new messages
                    count=1,  # Process one at a time
                    block=5000,  # Block for 5 seconds waiting for messages
                )

                if not messages:
                    continue

                for stream_name, stream_messages in messages:
                    for message_id, data in stream_messages:
                        event_id = data.get("event_id")
                        if not event_id:
                            logger.warning(f"Message {message_id} has no event_id, skipping")
                            await self.redis.xack(self.stream, self.group, message_id)
                            continue

                        logger.info(f"Processing message {message_id}: event_id={event_id}")

                        try:
                            await self.processor.process_event(event_id)
                            # ACK on success
                            await self.redis.xack(self.stream, self.group, message_id)
                            logger.info(f"Message {message_id} processed and ACKed")

                        except Exception as e:
                            logger.error(
                                f"Failed to process message {message_id}: {e}"
                            )
                            # Move to DLQ
                            await self._send_to_dlq(message_id, event_id, str(e))
                            # ACK the original to prevent infinite retry
                            await self.redis.xack(self.stream, self.group, message_id)

            except asyncio.CancelledError:
                logger.info("Consumer cancelled, shutting down...")
                break
            except Exception as e:
                logger.error(f"Consumer error: {e}", exc_info=True)
                await asyncio.sleep(5)  # Backoff on errors

        logger.info("Consumer stopped")

    async def _send_to_dlq(
        self, message_id: str, event_id: str, error: str
    ) -> None:
        """Send a failed message to the Dead Letter Queue."""
        await self.redis.xadd(
            self.dlq_stream,
            {
                "original_message_id": message_id,
                "event_id": event_id,
                "error": error[:500],
            },
        )
        logger.warning(
            f"Message {message_id} (event_id={event_id}) sent to DLQ: {error[:100]}"
        )

    async def stop(self) -> None:
        """Gracefully stop the consumer."""
        self.running = False
        await self.redis.aclose()
        logger.info("Consumer shutdown complete")
