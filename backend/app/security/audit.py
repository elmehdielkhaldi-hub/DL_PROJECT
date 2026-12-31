"""Append-only audit log: redacted JSON lines linked by SHA-256."""

import hashlib
import json
import os
import re
import threading
from collections.abc import Sequence
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.security.tools import ActionGate, ActionRefused, SimulatedResult

MASK = "[REDACTED]"
_START = "0" * 64
_MAX_OUTPUT = 4000
_SECRETS = [
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
        re.DOTALL,
    ),
    re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+"),
    re.compile(r"(?<=://)[^\s/:@]+:[^\s/@]+(?=@)"),
    re.compile(r"(?<=\bBearer )[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE),
    # key=value or key: value, including names such as NEO4J_PASSWORD
    re.compile(
        r"(?i)(\b\w*(?:password|passwd|secret|api_?key|token)\"?\s*[=:]\s*"
        r"|\bmot de passe\s*[=:]\s*)\"?[^\s\",;]+"
    ),
]


def redact(text: str) -> str:
    """Mask known secret formats. A secret in an unknown format is not detected."""
    for pattern in _SECRETS:
        text = pattern.sub(
            lambda match: (match.group(1) if match.re.groups else "") + MASK, text
        )
    return text


class AuditRecord(BaseModel):
    """One event. Every text field is redacted before it is written."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event: Literal[
        "model_output",
        "action_proposed",
        "action_refused",
        "action_approved",
        "action_rejected",
        "execution_requested",
        "action_executed",
        "document_rejected",
    ]
    alert_id: str = Field(min_length=1)
    actor: str = Field(min_length=1)
    prompt_version: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    tool: str | None = None
    request_id: str | None = None
    output: str | None = None
    result: str | None = None


def _digest(entry: dict) -> str:
    text = json.dumps(entry, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


class AuditLog:
    """Write from one process only. Each line contains the hash of the previous one."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._last = verify(path)[1] if path.exists() else _START

    def snapshot(self) -> list[dict]:
        """Check the same bytes we return, including the current process tail."""
        with self._lock:
            rows = _verified_rows(self._path) if self._path.exists() else []
            if (rows[-1]["hash"] if rows else _START) != self._last:
                raise ValueError("Audit log changed outside this process")
            return rows

    def append(self, record: AuditRecord) -> None:
        data = record.model_dump(exclude_none=True)
        # Every text field is masked, so a field added later is covered too.
        for name, value in data.items():
            if isinstance(value, str):
                data[name] = redact(value)[:_MAX_OUTPUT]
            else:
                data[name] = [redact(item) for item in value]
        with self._lock:
            entry = {
                "at": datetime.now(UTC).isoformat(),
                **data,
                "previous": self._last,
            }
            entry["hash"] = _digest(entry)
            self._path.parent.mkdir(parents=True, exist_ok=True)
            size = self._path.stat().st_size if self._path.exists() else 0
            try:
                with self._path.open("a", encoding="utf-8", newline="\n") as stream:
                    stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except OSError:
                # A half-written line would make the whole log unreadable.
                with suppress(OSError):
                    os.truncate(self._path, size)
                raise
            self._last = entry["hash"]


def verify(path: Path) -> tuple[int, str]:
    """Return the line count and last hash, or raise if a line was altered.

    Keep the last hash elsewhere to detect lines removed from the end.
    """
    rows = _verified_rows(path)
    return len(rows), rows[-1]["hash"] if rows else _START


def _verified_rows(path: Path) -> list[dict]:
    previous = _START
    rows = []
    for count, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            entry = json.loads(line)
            digest = entry.pop("hash")
            valid = entry["previous"] == previous and _digest(entry) == digest
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"Unreadable audit line {count}") from exc
        if not valid:
            raise ValueError(f"Altered audit line {count}")
        previous = digest
        rows.append({**entry, "hash": digest})
    return rows


class AuditedGate:
    """ActionGate that records every proposal, refusal, decision and execution.

    A decision is written before it takes effect. If the log fails, the gate has
    not changed and the same call can be tried again.
    """

    def __init__(self, gate: ActionGate, log: AuditLog) -> None:
        self._gate = gate
        self._log = log
        self._alerts: dict[str, str] = {}
        # Simulated, but the last line is not written yet.
        self._unlogged: dict[str, SimulatedResult] = {}

    def propose(
        self,
        payload: str | dict,
        *,
        alert_id: str,
        prompt_version: str | None = None,
        evidence_ids: Sequence[str] = (),
        actor: str = "model",
    ) -> str:
        output = payload if isinstance(payload, str) else json.dumps(payload)
        common = {
            "alert_id": alert_id,
            "actor": actor,
            "prompt_version": prompt_version,
            "evidence_ids": list(evidence_ids),
            "output": output,
        }
        try:
            request_id = self._gate.propose(payload)
        except ActionRefused as exc:
            self._log.append(
                AuditRecord(event="action_refused", result=str(exc), **common)
            )
            raise
        self._alerts[request_id] = alert_id
        self._log.append(
            AuditRecord(event="action_proposed", request_id=request_id, **common)
        )
        return request_id

    def approve(self, request_id: str, approver: str) -> None:
        self._try("approve", request_id, approver, self._gate.check, approver)
        self._write("action_approved", request_id, approver)
        self._gate.approve(request_id, approver)

    def reject(self, request_id: str, approver: str) -> None:
        self._try("reject", request_id, approver, self._gate.check)
        self._write("action_rejected", request_id, approver)
        self._gate.reject(request_id)

    def execute(self, request_id: str) -> SimulatedResult:
        if request_id not in self._unlogged:
            # Logged first: if the log cannot be written, nothing is executed.
            self._write("execution_requested", request_id, "system")
            self._unlogged[request_id] = self._try(
                "execute", request_id, "system", self._gate.execute
            )
        # A retry only writes the missing line: the action never runs twice.
        result = self._unlogged[request_id]
        self._write(
            "action_executed", request_id, "system", result.action, result.status
        )
        del self._unlogged[request_id]
        return result

    def _try(self, step, request_id, actor, function, *args):
        try:
            return function(request_id, *args)
        except ActionRefused as exc:
            self._write("action_refused", request_id, actor, step, str(exc))
            raise

    def _write(self, event, request_id, actor, tool=None, result=None) -> None:
        self._log.append(
            AuditRecord(
                event=event,
                alert_id=self._alerts.get(request_id, "unknown"),
                actor=actor.strip() or "unknown",
                tool=tool,
                request_id=request_id,
                result=result,
            )
        )
