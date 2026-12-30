"""Check how result files become MLflow runs. No server is needed."""

import json
from pathlib import Path

import pytest

from scripts.track_experiments import digest, flatten, read_runs

RESULTS = Path(__file__).parents[2] / "experiments" / "results"


def write(folder: Path, name: str, data: dict) -> Path:
    path = folder / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_flatten_keeps_numbers_only() -> None:
    data = {"a": {"b": 1, "text": "x", "flag": True, "none": None}, "l": [1], "T1@5": 2}
    assert flatten(data) == {"a/b": 1.0, "T1_5": 2.0}


def test_validation_and_test_scores_go_to_separate_experiments(tmp_path: Path) -> None:
    scores = {"macro_f1": 0.5, "confusion_matrix": {"TruePositive": {"Invalid": 3}}}
    val = read_runs(write(tmp_path, "qwen_finetuned_int4_val.json", scores))[0]
    test = read_runs(write(tmp_path, "detector_test.json", scores))[0]
    assert (val.experiment, test.experiment) == ("triage-val", "triage-test")
    path = write(tmp_path, "qwen_val_default_penalty.json", scores)
    assert read_runs(path)[0].experiment == "triage-val"
    assert val.params["precision"] == "INT4 NF4"
    assert val.metrics["confusion_matrix/TruePositive/Invalid"] == 3


def test_each_retrieval_mode_is_a_run(tmp_path: Path) -> None:
    summary = {"no_rag": {"questions": 2}, "hybrid": {"all": {"recall_at_5": 0.7}}}
    path = write(tmp_path, "rag_comparison_v1.json", {"top_k": 5, "summary": summary})
    runs = {run.params["mode"]: run.metrics for run in read_runs(path)}
    assert runs == {"no_rag": {"questions": 2.0}, "hybrid": {"all/recall_at_5": 0.7}}


def test_digest_ignores_windows_line_endings(tmp_path: Path) -> None:
    (tmp_path / "a").write_bytes(b"{\n}\n")
    (tmp_path / "b").write_bytes(b"{\r\n}\r\n")
    assert digest(tmp_path / "a") == digest(tmp_path / "b")


@pytest.mark.parametrize("path", sorted(RESULTS.glob("*.json")), ids=lambda p: p.stem)
def test_every_committed_result_can_be_recorded(path: Path) -> None:
    runs = read_runs(path)
    assert runs and all(run.metrics for run in runs)
    assert len({run.name for run in runs}) == len(runs)


def test_main_scores_match_the_result_file() -> None:
    path = RESULTS / "qwen_qlora_test.json"
    expected = json.loads(path.read_text(encoding="utf-8"))["results"]
    for run in read_runs(path):
        scores = expected[run.params["variant"]]["all"]
        assert run.metrics["macro_f1"] == scores["macro_f1"]
