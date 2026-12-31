"""Response actions: closed list, default deny, simulated execution.

The model can only propose an action. A human then approves it.
No system command is ever built or run.
"""

import json
import uuid
from dataclasses import dataclass
from types import MappingProxyType

from pydantic import BaseModel, ConfigDict, Field, ValidationError

# Letters, digits and . _ : - only, so no spaces or shell metacharacters.
IDENTIFIER = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$"


class ActionRefused(Exception):
    """The request is not allowed."""


class _Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class HostParameters(_Parameters):
    host_id: str = Field(pattern=IDENTIFIER)


class AccountParameters(_Parameters):
    account_id: str = Field(pattern=IDENTIFIER)


class IpParameters(_Parameters):
    ip_id: str = Field(pattern=IDENTIFIER)


class IncidentParameters(_Parameters):
    incident_id: str = Field(pattern=IDENTIFIER)


ACTIONS = MappingProxyType(
    {
        "isolate_host": HostParameters,
        "disable_account": AccountParameters,
        "block_ip": IpParameters,
        "open_ticket": IncidentParameters,
    }
)


@dataclass(frozen=True)
class SimulatedResult:
    action: str
    parameters: dict[str, str]
    approver: str
    status: str = "simulated"


@dataclass
class _Request:
    action: str
    parameters: _Parameters
    approver: str | None = None


class ActionGate:
    """Hold requests in memory between proposal and execution.

    `propose` receives model output. Only the route used by the human analyst may
    call `approve` and `reject`; agents must never call them.
    """

    def __init__(self) -> None:
        self._requests: dict[str, _Request] = {}

    def propose(self, payload: str | dict) -> str:
        """Validate a proposal and return its request ID."""
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError as exc:
                raise ActionRefused("The proposal is not valid JSON.") from exc
        if not isinstance(payload, dict) or set(payload) != {"action", "parameters"}:
            raise ActionRefused("Expected fields: action and parameters, nothing else.")
        action = payload["action"]
        if not isinstance(action, str) or action not in ACTIONS:
            raise ActionRefused("Unknown action.")
        try:
            parameters = ACTIONS[action].model_validate(payload["parameters"])
        except ValidationError as exc:
            raise ActionRefused(f"Invalid parameters for {action}.") from exc
        request_id = uuid.uuid4().hex
        self._requests[request_id] = _Request(action, parameters)
        return request_id

    def check(self, request_id: str, approver: str | None = None) -> None:
        """Raise if a decision would be refused. Nothing changes."""
        self._get(request_id)
        if approver is not None and not approver.strip():
            raise ActionRefused("An approval needs an approver name.")

    def approve(self, request_id: str, approver: str) -> None:
        self.check(request_id, approver)
        self._get(request_id).approver = approver.strip()

    def reject(self, request_id: str) -> None:
        self._get(request_id)
        del self._requests[request_id]

    def execute(self, request_id: str) -> SimulatedResult:
        """Simulate an approved action. An approval can be used only once."""
        request = self._get(request_id)
        if request.approver is None:
            raise ActionRefused("Action not approved.")
        del self._requests[request_id]
        return SimulatedResult(
            request.action, request.parameters.model_dump(), request.approver
        )

    def _get(self, request_id: str) -> _Request:
        if request_id not in self._requests:
            raise ActionRefused("Unknown or already handled request.")
        return self._requests[request_id]
