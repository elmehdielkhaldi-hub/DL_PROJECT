"""Verify local model provenance without downloading model weights."""

import hashlib
import json
from pathlib import Path

import pytest

from scripts import manage


def test_download_model_records_the_published_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "cached.gguf"
    payload = b"GGUF synthetic fixture"
    source.write_bytes(payload)
    monkeypatch.setattr(manage, "LOCAL", tmp_path)
    monkeypatch.setenv("HF_MODEL_REPO", "team/demo")
    monkeypatch.setenv("HF_MODEL_REVISION", "a" * 40)
    monkeypatch.setenv("HF_MODEL_FILENAME", "demo.gguf")
    monkeypatch.setattr("huggingface_hub.hf_hub_download", lambda **_: str(source))

    for _ in range(2):
        manage.download_model()

    models = tmp_path / "models"
    assert (models / "model.gguf").read_bytes() == payload
    manifest = json.loads((models / "model-manifest.json").read_text(encoding="utf-8"))
    assert manifest == {
        "repo_id": "team/demo",
        "revision": "a" * 40,
        "filename": "demo.gguf",
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload),
    }
