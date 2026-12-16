"""Deterministic inference double for local tests."""

from app.inference.client import InferenceClient


class FakeInferenceClient(InferenceClient):
    """Return caller-supplied text without loading a model or using the network."""

    def __init__(self, response: str) -> None:
        """Set the exact text to return on each generation call."""
        self._response = response

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        """Return the fixture text independently of the prompt and options."""
        return self._response
