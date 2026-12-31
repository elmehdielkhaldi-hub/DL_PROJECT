"""One opt-in OTLP/HTTP JSON batch per alert. Never serialize agent state."""

import asyncio
import base64
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from functools import wraps
from http.client import HTTPConnection
from pathlib import Path

from app.security.output_guard import OutputRefused

logger = logging.getLogger(__name__)
_active: ContextVar[list[dict] | None] = ContextVar("investigation_trace", default=None)
_parent: ContextVar[dict | None] = ContextVar("active_node", default=None)
_prompt: ContextVar[str | None] = ContextVar("active_prompt", default=None)
_deadline: ContextVar[asyncio.Timeout | None] = ContextVar(
    "agent_deadline", default=None
)
CONFIG = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / ".config"))
    / "CyberSOC/langfuse.env"
)


def _export(spans):
    values = dict(
        line.split("=", 1)
        for line in CONFIG.read_text(encoding="utf8").splitlines()
        if line
    )
    pair = values["LANGFUSE_PUBLIC_KEY"] + ":" + values["LANGFUSE_SECRET_KEY"]
    auth = base64.b64encode(pair.encode()).decode()
    payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": [_attr("service.name", "cybersoc-y7")]},
                "scopeSpans": [
                    {"scope": {"name": "cybersoc.investigation"}, "spans": spans}
                ],
            }
        ]
    }
    conn = HTTPConnection("127.0.0.1", 3100, timeout=2)
    try:
        conn.request(
            "POST",
            "/api/public/otel/v1/traces",
            json.dumps(payload).encode(),
            headers={
                "Authorization": "Basic " + auth,
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("OTLP request failed")
        result = json.loads(response.read(65536) or b"{}")
        if int(result.get("partialSuccess", {}).get("rejectedSpans", 0)):
            raise RuntimeError("OTLP rejected observations")
    finally:
        conn.close()


def _attr(key, value):
    return {"key": key, "value": {"stringValue": value}}


def _start(name, kind, parent=None):
    span = {
        "traceId": parent["traceId"] if parent else secrets.token_hex(16),
        "spanId": secrets.token_hex(8),
        "name": name,
        "kind": 1,
        "startTimeUnixNano": str(time.time_ns()),
        "attributes": [_attr("langfuse.observation.type", kind)],
        "status": {"code": 1},
    }
    if parent:
        span["parentSpanId"] = parent["spanId"]
        span["attributes"].extend(
            attr
            for attr in parent["attributes"]
            if attr["key"] == "langfuse.observation.metadata.mode"
        )
    return span


def _failure(span, exc):
    reason = (
        "refused"
        if isinstance(exc, OutputRefused)
        else "timeout"
        if isinstance(exc, TimeoutError)
        else "failed"
    )
    span["status"] = {"code": 2, "message": reason}
    span["attributes"].append(_attr("langfuse.observation.level", "ERROR"))


def _usage(raw):
    if not isinstance(raw, dict):
        return None
    incoming, outgoing = raw.get("prompt_tokens"), raw.get("completion_tokens")
    if any(type(n) is not int or not 0 <= n <= 2**31 - 1 for n in (incoming, outgoing)):
        return None
    total = raw.get("total_tokens", incoming + outgoing)
    if type(total) is not int or total != incoming + outgoing:
        return None
    return {"input": incoming, "output": outgoing, "total": total}


@contextmanager
def prompt_version(version, *, deadline=None):
    token = _prompt.set(version)
    timer = _deadline.set(deadline)
    try:
        yield
    finally:
        _deadline.reset(timer)
        _prompt.reset(token)


@contextmanager
def generation(model):
    """Keep usage local to this request, even under concurrent inference."""
    spans = _active.get()
    # Only real Qwen runs may emit generation metrics. Keep the agent trace
    # for simulations, even when the caller supplies a local model client.
    if (
        spans is None
        or _attr("langfuse.observation.metadata.mode", "qwen")
        not in spans[0]["attributes"]
    ):
        yield lambda raw: None
        return
    parent = _parent.get()
    if parent is None or parent["traceId"] != spans[0]["traceId"]:
        parent = spans[0]
    span = _start("Local chat", "generation", parent)
    spans.append(span)
    attrs = span["attributes"]
    version = _prompt.get()
    if version in ("investigation_v1", "investigation_v2"):
        attrs.extend(
            [
                _attr("langfuse.observation.prompt.name", "investigation"),
                {
                    "key": "langfuse.observation.prompt.version",
                    "value": {"intValue": version[-1]},
                },
                _attr("langfuse.observation.metadata.prompt_version", version),
            ]
        )
    if model in ("qwen2.5:3b-instruct-q4_K_M", "Qwen/Qwen2.5-3B-Instruct"):
        span["name"] = "Qwen2.5-3B-Instruct"
        attrs.append(_attr("langfuse.observation.model.name", model))
    counts = None

    def record(raw):
        nonlocal counts
        counts = _usage(raw)

    try:
        yield record
    except asyncio.CancelledError as exc:
        # The outer timeout converts cancellation to TimeoutError after this exit.
        timer = _deadline.get()
        _failure(span, TimeoutError() if timer and timer.expired() else exc)
        raise
    except BaseException as exc:
        _failure(span, exc)
        raise
    finally:
        span["endTimeUnixNano"] = str(time.time_ns())
        if counts is not None:
            attrs.append(
                _attr("langfuse.observation.usage_details", json.dumps(counts))
            )
        else:
            attrs.append(_attr("langfuse.observation.metadata.usage", "unavailable"))


def observe(name, kind="agent"):
    """Instrument one graph node, exporting only counts of known collections."""

    def decorate(fn):
        @wraps(fn)
        async def wrapped(state):
            spans = _active.get()
            if spans is None:
                return await fn(state)
            span = _start(name, kind, spans[0])
            spans.append(span)
            token = _parent.set(span)
            try:
                update = await fn(state)
                for key in (
                    "graph_evidence",
                    "threat_evidence",
                    "threat_unknown",
                    "shared_links",
                ):
                    if isinstance(update.get(key), (list, dict)):
                        span["attributes"].append(
                            _attr(
                                "langfuse.observation.metadata." + key,
                                str(len(update[key])),
                            )
                        )
                return update
            except BaseException as exc:
                _failure(span, exc)
                raise
            finally:
                _parent.reset(token)
                span["endTimeUnixNano"] = str(time.time_ns())

        return wrapped

    return decorate


@asynccontextmanager
async def trace_investigation(mode, *, name="CyberSOC Investigation"):
    """Wrap one ainvoke or the full consumption of one astream."""
    root = _start(name, "chain")
    if mode in ("fake", "preview", "qwen"):
        root["attributes"].append(_attr("langfuse.observation.metadata.mode", mode))
    spans = [root]
    token = _active.set(spans)
    try:
        yield root["traceId"]
    except BaseException as exc:
        _failure(root, exc)
        raise
    finally:
        _active.reset(token)
        root["endTimeUnixNano"] = str(time.time_ns())
        try:
            await asyncio.wait_for(asyncio.to_thread(_export, spans), timeout=3)
        except Exception:
            logger.warning("Langfuse export unavailable. Trace %s", root["traceId"])
