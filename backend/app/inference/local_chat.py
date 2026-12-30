"""Loopback adapter for a provisioned local chat server."""

import asyncio
import json
import math
from http.client import HTTPConnection

from app.llmops.langfuse import generation


class LocalChatClient:
    def __init__(self, model: str, *, port: int = 8081, timeout_s: float = 120):
        if not model.strip() or not 1 <= port <= 65535:
            raise ValueError("Invalid local model or port")
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("Invalid timeout")
        self.model = model
        self.port = port
        self.timeout_s = timeout_s

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        payload = {"model": self.model, "messages": messages, "stream": False}
        if max_tokens is not None:
            if type(max_tokens) is not int or max_tokens <= 0:
                raise ValueError("Invalid token limit")
            payload["max_tokens"] = max_tokens
        if temperature is not None:
            if not math.isfinite(temperature) or temperature < 0:
                raise ValueError("Invalid temperature")
            payload["temperature"] = temperature
        with generation(self.model) as record:
            async with asyncio.timeout(self.timeout_s):
                result = await asyncio.to_thread(self._post, payload)
            if isinstance(result, dict):
                record(result.get("usage"))
            try:
                choice = result["choices"][0]
                content = choice["message"]["content"]
                if (
                    choice["finish_reason"] != "stop"
                    or not isinstance(content, str)
                    or not content.strip()
                ):
                    raise ValueError
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                raise RuntimeError("Incomplete local inference response") from exc
            return content

    def _post(self, payload: dict) -> dict:
        conn = HTTPConnection("127.0.0.1", self.port, timeout=self.timeout_s)
        try:
            conn.request(
                "POST",
                "/v1/chat/completions",
                json.dumps(payload).encode(),
                {"Content-Type": "application/json"},
            )
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Local inference failed (HTTP {response.status})")
            try:
                return json.loads(response.read(65536))
            except ValueError as exc:
                raise RuntimeError("Incomplete local inference response") from exc
        finally:
            conn.close()
