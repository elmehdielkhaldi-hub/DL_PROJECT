"""Model-independent text generation interface."""

from typing import Protocol


class InferenceClient(Protocol):
    """Generate text through a configured model adapter."""

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        """Return generated text for one request.

        Keep system instructions separate from the input prompt, which may
        contain untrusted data. Omitted sampling options use adapter defaults.
        A supplied token limit must be positive and temperature must be finite
        and non-negative. Adapters configure the model, endpoint and timeout
        and propagate failures instead of returning text that looks successful.
        """
        ...
