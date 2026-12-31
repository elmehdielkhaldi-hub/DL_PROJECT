"""Local, single-process review queue. No approval executes a tool."""

import json
import os
import secrets
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.security.audit import AuditedGate, AuditLog
from app.security.tools import ACTIONS, ActionGate, ActionRefused

KEY_PATH = (
    Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local")
    / "CyberSOC"
    / "review.key"
)
Decision = Literal["approve", "reject"]


class ReviewEvent(BaseModel):
    at: str
    event: str
    actor: str
    request_id: str | None
    action: str | None
    target: str | None
    pending: bool


class ReviewQueue:
    def __init__(self, path: Path):
        self._lock = threading.Lock()
        self._log = AuditLog(path)
        self._gate = AuditedGate(ActionGate(), self._log)
        self._pending: dict[str, str] = {}

    def propose(self, payload, *, alert_id, **metadata) -> str:
        with self._lock:
            self._log.snapshot()
            key = self._gate.propose(payload, alert_id=alert_id, **metadata)
            self._pending[key] = alert_id
            return key

    def decide(self, alert_id: str, key: str, decision: Decision, actor: str):
        with self._lock:
            self._log.snapshot()
            if self._pending.get(key) != alert_id:
                raise ActionRefused("Not pending for this alert")
            # Fail closed if the journal write fails after ActionGate changes state.
            del self._pending[key]
            if decision == "approve":
                self._gate.approve(key, actor)
            elif decision == "reject":
                self._gate.reject(key, actor)
            else:
                raise ValueError("Unknown decision")

    def events(self, alert_id: str) -> list[ReviewEvent]:
        with self._lock:
            events = []
            actions = {}
            for row in self._log.snapshot():
                if row["alert_id"] != alert_id or not row["event"].startswith(
                    "action_"
                ):
                    continue
                key = row.get("request_id")
                if row["event"] == "action_proposed":
                    payload = json.loads(row["output"])
                    action = payload["action"]
                    params = ACTIONS[action].model_validate(payload["parameters"])
                    actions[key] = (action, next(iter(params.model_dump().values())))
                action, target = actions.get(key, (None, None))
                events.append(
                    ReviewEvent(
                        at=row["at"],
                        actor=row["actor"],
                        event=row["event"],
                        request_id=key,
                        action=action,
                        target=target,
                        pending=row["event"] == "action_proposed"
                        and self._pending.get(key) == alert_id,
                    )
                )
            return events[::-1]


def authorized(value: str) -> bool:
    expected = KEY_PATH.read_bytes().strip()
    return len(expected) >= 32 and secrets.compare_digest(
        value.encode(), b"Bearer " + expected
    )


if __name__ == "__main__":
    KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not KEY_PATH.exists():
        with os.fdopen(
            os.open(KEY_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as stream:
            stream.write(secrets.token_urlsafe(32))
    print("Review key file:", KEY_PATH)
