"""Validate the GUIDE training entry point using synthetic records only."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from models.fine_tuning.train_qlora import (
    file_hash,
    prepare_examples,
    restore_fp32_trainable_parameters,
)


@pytest.fixture
def guide_files(tmp_path: Path) -> tuple[Path, Path]:
    """Create a minimal dataset with a manifest and a separate prompt."""
    prompt = tmp_path / "prompt.json"
    prompt.write_text(
        json.dumps(
            {"system": "Return only the triage JSON.", "user_template": "{text}"}
        ),
        encoding="utf-8",
    )
    files = {}
    for split in ("train", "val"):
        path = tmp_path / f"{split}.jsonl"
        path.write_text(
            json.dumps(
                {
                    "uid": split,
                    "split": split,
                    "text": "Synthetic alert",
                    "label": "TruePositive",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        files[path.name] = {"sha256": file_hash(path)}
    (tmp_path / "manifest.json").write_text(
        json.dumps({"files": files}), encoding="utf-8"
    )
    return tmp_path, prompt


def test_guide_formats_supervised_completion(guide_files: tuple[Path, Path]) -> None:
    examples, report = prepare_examples(*guide_files)
    row = examples["train"][0]
    assert row["prompt"][-1] == {"role": "user", "content": "Synthetic alert"}
    assert json.loads(row["completion"][0]["content"]) == {"triage": "TruePositive"}
    assert report["rows"] == {"train": 1, "val": 1}
    assert report["distinct_val_texts_also_in_train"] == 1


@pytest.mark.parametrize(
    ("update", "error"),
    [
        ({"uid": "train"}, "Duplicate"),
        ({"text": "Target: TruePositive"}, "Invalid label or incident text"),
        ({"split": "test"}, "Invalid split"),
    ],
)
def test_guide_rejects_unsafe_split_content(
    guide_files: tuple[Path, Path], update: dict[str, str], error: str
) -> None:
    directory, prompt = guide_files
    val = directory / "val.jsonl"
    row = json.loads(val.read_text(encoding="utf-8"))
    val.write_text(json.dumps(row | update) + "\n", encoding="utf-8")
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["val.jsonl"]["sha256"] = file_hash(val)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        prepare_examples(directory, prompt)


def test_guide_rejects_changed_file(guide_files: tuple[Path, Path]) -> None:
    directory, prompt = guide_files
    (directory / "train.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        prepare_examples(directory, prompt)


def test_fp16_setup_restores_trainable_weights_without_touching_frozen_base() -> None:
    trainable_data, frozen_data = Mock(), Mock()
    adapter = SimpleNamespace(requires_grad=True, data=trainable_data)
    base_weight = SimpleNamespace(requires_grad=False, data=frozen_data)
    model = SimpleNamespace(parameters=lambda: iter((adapter, base_weight)))

    restore_fp32_trainable_parameters(model)

    assert adapter.data is trainable_data.float.return_value
    assert base_weight.data is frozen_data
    trainable_data.float.assert_called_once_with()
    frozen_data.float.assert_not_called()
