import json
import logging

from pydantic import ValidationError

from app.llm.client import OllamaClient, load_prompt
from app.models.schemas import ClassificationResult

logger = logging.getLogger(__name__)


class Classifier:
    """Classifies webhook payloads into shipment, invoice, or unclassified."""

    def __init__(self):
        self.client = OllamaClient()
        self.prompt_template = load_prompt("classify.txt")

    async def classify(self, payload: dict) -> ClassificationResult:
        """
        Classify a raw webhook payload using the LLM.

        Args:
            payload: The raw webhook JSON payload

        Returns:
            ClassificationResult with event_type and confidence

        Raises:
            ValueError: If classification fails after retries
        """
        # Format the prompt with the payload
        prompt = self.prompt_template.replace("{payload}", json.dumps(payload, indent=2))

        # Call LLM
        raw_result = await self.client.generate(prompt)

        # Validate with Pydantic
        try:
            result = ClassificationResult(**raw_result)
        except ValidationError as e:
            logger.error(f"LLM classification output validation failed: {e}")
            raise ValueError(f"Invalid classification result: {e}")

        # Validate event_type is one of the expected values
        valid_types = {"shipment", "invoice", "unclassified"}
        if result.event_type not in valid_types:
            logger.warning(
                f"LLM returned unexpected event_type: {result.event_type}, "
                f"defaulting to 'unclassified'"
            )
            result.event_type = "unclassified"

        logger.info(
            f"Classified as '{result.event_type}' (confidence: {result.confidence:.2f})"
        )
        return result
