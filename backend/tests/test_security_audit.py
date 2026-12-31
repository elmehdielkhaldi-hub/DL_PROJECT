"""Check redaction, the audit chain and the audited action gate."""

import json
from pathlib import Path

import pytest

from app.security.audit import MASK, AuditedGate, AuditLog, AuditRecord, redact, verify
from app.security.tools import ActionGate, ActionRefused

# Fake values, split so that no secret scanner flags this file.
FAKE_HF = "hf_" + "a1B2" * 8
FAKE_GITHUB = "ghp_" + "a1B2" * 9
PROPOSAL = {"action": "block_ip", "parameters": {"ip_id": "7:56"}}


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        (f"token {FAKE_HF}.", FAKE_HF),
        (f"see {FAKE_GITHUB}", FAKE_GITHUB),
        ("NEO4J_PASSWORD=pass-42 next", "pass-42"),
        ('{"api_key": "pass-42"}', "pass-42"),
        ("bolt://neo4j:pass-42@host:7687", "pass-42"),
        ("Authorization: Bearer abc.def-123456", "abc.def-123456"),
        ("mot de passe : pass-42", "pass-42"),
        ("-----BEGIN " + "PRIVATE KEY-----\nMIIabc\n", "MIIabc"),
    ],
)
def test_redact_known_formats(text, secret):
    assert secret not in redact(text)
    assert MASK in redact(text)


@pytest.mark.parametrize(
    "text",
    [
        "Réinitialiser le mot de passe du compte 14:36.",
        "Password spray on T1110.003, 64 tokens generated.",
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "https://attack.mitre.org/techniques/T1078/004",
    ],
)
def test_redact_keeps_normal_text(text):
    assert redact(text) == text


def test_audited_gate_records_the_whole_story(tmp_path):
    path = tmp_path / "audit.jsonl"
    gate = AuditedGate(ActionGate(), AuditLog(path))
    request = gate.propose(
        PROPOSAL, alert_id="7-42:101", prompt_version="v1", evidence_ids=["s1"]
    )
    with pytest.raises(ActionRefused):
        gate.execute(request)
    gate.approve(request, "Amine")
    assert gate.execute(request).status == "simulated"
    with pytest.raises(ActionRefused):
        gate.execute(request)
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [line["event"] for line in lines] == [
        "action_proposed",
        "execution_requested",
        "action_refused",
        "action_approved",
        "execution_requested",
        "action_executed",
        "execution_requested",
        "action_refused",
    ]
    assert {line["alert_id"] for line in lines} == {"7-42:101"}
    assert lines[0]["prompt_version"] == "v1" and lines[0]["evidence_ids"] == ["s1"]
    assert lines[3]["actor"] == "Amine"
    assert verify(path)[0] == 8


def test_refused_proposal_is_logged_without_its_secret(tmp_path):
    path = tmp_path / "audit.jsonl"
    gate = AuditedGate(ActionGate(), AuditLog(path))
    with pytest.raises(ActionRefused):
        gate.propose(f"run it with {FAKE_HF}", alert_id="a")
    text = path.read_text(encoding="utf-8")
    assert "action_refused" in text and MASK in text and FAKE_HF not in text


def test_rejected_request_cannot_run(tmp_path):
    gate = AuditedGate(ActionGate(), AuditLog(tmp_path / "audit.jsonl"))
    request = gate.propose(PROPOSAL, alert_id="a")
    gate.reject(request, "Amine")
    with pytest.raises(ActionRefused):
        gate.approve(request, "Amine")


def test_nothing_runs_when_the_log_is_unavailable(tmp_path):
    path = tmp_path / "audit.jsonl"
    inner = ActionGate()
    gate = AuditedGate(inner, AuditLog(path))
    request = gate.propose(PROPOSAL, alert_id="a")
    gate.approve(request, "Amine")
    path.unlink()
    path.mkdir()
    with pytest.raises(OSError):
        gate.execute(request)
    assert inner.execute(request).status == "simulated"  # still waiting, not consumed


def break_log(monkeypatch, log, *, after=0):
    """Fail every write after the given number of lines. Return the repair."""
    write, left = log.append, [after]

    def append(record):
        if left[0] == 0:
            raise OSError("disk full")
        left[0] -= 1
        write(record)

    monkeypatch.setattr(log, "append", append)
    return lambda: monkeypatch.setattr(log, "append", write)


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_a_decision_that_is_not_logged_has_no_effect(tmp_path, monkeypatch, decision):
    log, inner = AuditLog(tmp_path / "audit.jsonl"), ActionGate()
    gate = AuditedGate(inner, log)
    request = gate.propose(PROPOSAL, alert_id="a")
    repair = break_log(monkeypatch, log)
    with pytest.raises(OSError):
        getattr(gate, decision)(request, "Amine")
    with pytest.raises(ActionRefused, match="not approved"):
        inner.execute(request)
    repair()
    getattr(gate, decision)(request, "Amine")


def test_a_retry_writes_the_last_line_without_a_second_execution(tmp_path, monkeypatch):
    path = tmp_path / "audit.jsonl"
    log, inner = AuditLog(path), ActionGate()
    gate = AuditedGate(inner, log)
    request = gate.propose(PROPOSAL, alert_id="a")
    gate.approve(request, "Amine")
    repair = break_log(monkeypatch, log, after=1)
    with pytest.raises(OSError):
        gate.execute(request)
    repair()
    assert gate.execute(request).approver == "Amine"
    text = path.read_text(encoding="utf-8")
    assert text.count("execution_requested") == text.count("action_executed") == 1
    with pytest.raises(ActionRefused):
        gate.execute(request)


def test_a_half_written_line_is_removed(tmp_path, monkeypatch):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    record = AuditRecord(event="model_output", alert_id="a", actor="model")
    log.append(record)
    opened = Path.open

    def half(self, *args, **kwargs):
        stream = opened(self, *args, **kwargs)
        write = stream.write

        def fail(text):
            write(text[:20])
            stream.flush()
            raise OSError("disk full")

        stream.write = fail
        return stream

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", half)
        with pytest.raises(OSError):
            log.append(record)
    assert verify(path)[0] == 1
    log.append(record)
    assert verify(path)[0] == 2


def filled_log(path):
    log = AuditLog(path)
    for name in ("a", "b", "c"):
        log.append(AuditRecord(event="model_output", alert_id=name, actor="model"))
    return path.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("change", ["edit", "remove", "swap", "garbage"])
def test_altered_log_is_detected(tmp_path, change):
    path = tmp_path / "audit.jsonl"
    lines = filled_log(path)
    if change == "edit":
        lines[1] = lines[1].replace('"b"', '"z"')
    elif change == "remove":
        del lines[1]
    elif change == "swap":
        lines[0], lines[1] = lines[1], lines[0]
    else:
        lines[1] = "[]"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="audit line"):
        verify(path)
    with pytest.raises(ValueError, match="audit line"):
        AuditLog(path)


def test_log_continues_after_a_restart(tmp_path):
    path = tmp_path / "audit.jsonl"
    filled_log(path)
    AuditLog(path).append(
        AuditRecord(event="model_output", alert_id="d", actor="model")
    )
    assert verify(path)[0] == 4


def test_no_text_field_keeps_a_secret(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    text_fields = {
        name: FAKE_HF for name in AuditRecord.model_fields if name != "event"
    } | {"evidence_ids": [FAKE_HF, "s1"]}
    log.append(AuditRecord(event="model_output", **text_fields))
    log.append(AuditRecord(event="model_output", alert_id="a", actor="model"))
    text = path.read_text(encoding="utf-8")
    assert FAKE_HF not in text
    entry = json.loads(text.splitlines()[0])
    assert entry["request_id"] == entry["prompt_version"] == MASK
    assert entry["evidence_ids"] == [MASK, "s1"]
    assert verify(path)[0] == 2


def test_gate_masks_the_identifiers_it_receives(tmp_path):
    path = tmp_path / "audit.jsonl"
    gate = AuditedGate(ActionGate(), AuditLog(path))
    gate.propose(PROPOSAL, alert_id="a", prompt_version=f"v1 {FAKE_GITHUB}")
    with pytest.raises(ActionRefused):
        gate.execute(FAKE_HF)
    text = path.read_text(encoding="utf-8")
    assert FAKE_HF not in text and FAKE_GITHUB not in text
    assert verify(path)[0] == 3
