import json
import logging
from pathlib import Path

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Load prompt templates at module level
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


def load_prompt(filename: str) -> str:
    """Load a prompt template from the prompts directory."""
    prompt_path = PROMPTS_DIR / filename
    return prompt_path.read_text()


class OllamaClient:
    """Client for interacting with the Ollama LLM API."""

    def __init__(self):
        self.base_url = settings.ollama_url
        self.model = settings.llm_model
        self.max_retries = settings.llm_max_retries

    async def generate(self, prompt: str, retries: int = 0) -> dict:
        """
        Send a prompt to Ollama and parse the JSON response.

        Args:
            prompt: The formatted prompt string
            retries: Current retry count

        Returns:
            Parsed JSON dict from the LLM response

        Raises:
            ValueError: If response is not valid JSON after all retries
        """
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": prompt,
                        "format": "json",  # Force JSON output
                        "stream": False,
                        "options": {
                            "temperature": 0.1,  # Low temp for deterministic output
                        },
                    },
                )
                response.raise_for_status()

            result = response.json()
            raw_text = result.get("response", "")

            # Parse the LLM response as JSON
            try:
                parsed = json.loads(raw_text)
                return parsed
            except json.JSONDecodeError as e:
                logger.warning(
                    f"LLM returned invalid JSON (attempt {retries + 1}/{self.max_retries}): {e}"
                )
                if retries < self.max_retries - 1:
                    return await self.generate(prompt, retries + 1)
                raise ValueError(
                    f"LLM failed to return valid JSON after {self.max_retries} attempts. "
                    f"Last response: {raw_text[:200]}"
                )

        except httpx.HTTPError as e:
            logger.error(f"Ollama API error (attempt {retries + 1}/{self.max_retries}): {e}")
            if retries < self.max_retries - 1:
                return await self.generate(prompt, retries + 1)
            raise ValueError(f"Ollama API failed after {self.max_retries} attempts: {e}")
