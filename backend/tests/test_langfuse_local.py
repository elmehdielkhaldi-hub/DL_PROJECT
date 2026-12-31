"""Check Y7 setup without Docker or a network connection."""

import io
from unittest.mock import patch

from scripts.langfuse_local import initialize, metrics, verify


def test_read_metrics_without_usage(capsys):
    row = {
        "type": "GENERATION",
        "name": "Qwen",
        "level": "DEFAULT",
        "startTime": "2026-12-28T18:00:00.000Z",
        "endTime": "2026-12-28T18:00:02.250Z",
    }
    with patch("scripts.langfuse_local._get", return_value=[row]):
        metrics({}, "a" * 32)
        first = capsys.readouterr().out
        assert "2.250 s" in first and "total=n/a" in first
        row["usageDetails"] = {"input": 12, "output": 3, "total": 15}
        metrics({}, "a" * 32)
        assert "input=12 output=3 total=15" in capsys.readouterr().out


def test_local_credentials_persist(tmp_path, capsys):
    path = tmp_path / "private/langfuse.env"
    initialize(path)
    original = path.read_bytes()
    initialize(path)
    assert path.read_bytes() == original
    values = dict(line.split("=", 1) for line in original.decode().splitlines())
    assert len(bytes.fromhex(values["LF_ENCRYPTION"])) == 32
    assert values["LANGFUSE_PUBLIC_KEY"].startswith("pk-lf-")
    assert values["LANGFUSE_SECRET_KEY"].startswith("sk-lf-")
    assert capsys.readouterr().out == ""


def test_check_requires_correct_project():
    keys = {"LANGFUSE_PUBLIC_KEY": "public", "LANGFUSE_SECRET_KEY": "private"}
    with patch("scripts.langfuse_local.HTTPConnection") as conn:
        for project in ["other", "cybersoc-y7"]:
            result = io.BytesIO(b'{"data":[{"id":"' + project.encode() + b'"}]}')
            result.status = 200
            conn.return_value.getresponse.return_value = result
            assert verify(keys) == (project == "cybersoc-y7")
            conn.assert_called_with("127.0.0.1", 3100, timeout=5)
