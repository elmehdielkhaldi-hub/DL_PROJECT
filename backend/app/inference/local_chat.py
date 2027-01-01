"""Adapter for a provisioned chat server: loopback, or the `inference` container."""

import asyncio
import json
import math
from http.client import HTTPConnection
from typing import Self
from urllib.parse import urlsplit

from app.llmops.langfuse import generation


# `inference` is the Compose service, reachable only inside its network.
HOSTS = ("127.0.0.1", "localhost", "inference")


class LocalChatClient:
    def __init__(
        self,
        model: str,
        *,
        host: str = "127.0.0.1",
        port: int = 8081,
        timeout_s: float = 120,
        without_lora: bool = False,
    ):
        # Prompts must stay on this machine: only known local names are accepted.
        if host not in HOSTS:
            raise ValueError("The chat server must be local")
        if not model.strip() or not 1 <= port <= 65535:
            raise ValueError("Invalid local model or port")
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("Invalid timeout")
        self.model = model
        self.host = host
        self.port = port
        self.timeout_s = timeout_s
        self.without_lora = without_lora

    @classmethod
    def from_url(
        cls,
        url: str,
        model: str,
        *,
        timeout_s: float = 120,
        without_lora: bool = False,
    ) -> Self:
        """Read the host and port of an address such as http://inference:8080/v1."""
        parts = urlsplit(url)
        if parts.scheme != "http" or parts.path.rstrip("/") != "/v1":
            raise ValueError("Expected http://host:port/v1")
        return cls(
            model,
            host=parts.hostname or "",
            port=parts.port or 80,
            timeout_s=timeout_s,
            without_lora=without_lora,
        )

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
        if self.without_lora:
            # llama.cpp applies the scale to this request only. MA loads one adapter.
            payload["lora"] = [{"id": 0, "scale": 0.0}]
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
        conn = HTTPConnection(self.host, self.port, timeout=self.timeout_s)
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
