"""Record the committed experiment results in the local MLflow server.

Each JSON file of experiments/results gives one run per configuration that was measured.
Nothing is computed here: the metrics are the numbers of the file. A result that is
already recorded is skipped, so the command can be run again after a new experiment.

Usage:
    python -m scripts.track_experiments --dry-run
    python -m scripts.track_experiments
"""

import argparse
import hashlib
import json
import os
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

RESULTS = Path("experiments/results")
DEFAULT_URI = "http://127.0.0.1:5000"
QWEN = "Qwen/Qwen2.5-3B-Instruct"
PHI = "microsoft/Phi-3.5-mini-instruct"
_FORBIDDEN = re.compile(r"[^\w\-. /]")

# Settings that the result files of the triage benchmark do not contain.
TRIAGE_PARAMS = {
    "phi_val": {"model": PHI, "precision": "FP16"},
    "qwen_val": {"model": QWEN, "precision": "FP16", "repetition_penalty": "1.0"},
    "qwen_val_default_penalty": {
        "model": QWEN,
        "precision": "FP16",
        "repetition_penalty": "1.05",
    },
    "detector_val": {"model": "detector rule"},
    "detector_test": {"model": "detector rule"},
    "majority_val": {"model": "majority class"},
    "majority_test": {"model": "majority class"},
    "qwen_finetuned_val": {"model": f"{QWEN} + QLoRA", "precision": "FP16"},
    "qwen_finetuned_fp16_val": {"model": f"{QWEN} + QLoRA", "precision": "FP16"},
    "qwen_finetuned_int8_val": {"model": f"{QWEN} + QLoRA", "precision": "INT8"},
    "qwen_finetuned_int4_val": {"model": f"{QWEN} + QLoRA", "precision": "INT4 NF4"},
}


@dataclass
class Run:
    """One measured configuration, ready to be sent to MLflow."""

    experiment: str
    name: str
    metrics: dict[str, float]
    params: dict[str, str] = field(default_factory=dict)


def flatten(value: object, prefix: str = "") -> dict[str, float]:
    """Return every number of nested dictionaries under a path-like metric name."""
    if isinstance(value, dict):
        found: dict[str, float] = {}
        for key, item in value.items():
            name = _FORBIDDEN.sub("_", str(key))
            found |= flatten(item, f"{prefix}/{name}" if prefix else name)
        return found
    if isinstance(value, bool) or not isinstance(value, int | float):
        return {}
    return {prefix: float(value)}


def texts(data: dict, *names: str) -> dict[str, str]:
    """Return the named settings of a file, without the missing ones."""
    return {name: str(data[name]) for name in names if data.get(name) is not None}


def triage(stem: str, data: dict) -> Iterator[Run]:
    """Score of one model on one GUIDE split. Splits never share an experiment."""
    split = "test" if "test" in stem.split("_") else "val"
    params = {"split": split, **TRIAGE_PARAMS.get(stem, {})}
    yield Run(f"triage-{split}", stem, flatten(data), params)


def qlora_test(stem: str, data: dict) -> Iterator[Run]:
    """Base and fine-tuned Qwen on test, measured in batches of eight in NF4."""
    names = ("base_model", "base_revision", "dataset_revision", "gpu")
    params = texts(data, *names, "quantization", "batch_size", "max_new_tokens")
    for variant, scores in data["results"].items():
        metrics = flatten(scores.pop("all")) | flatten(scores)
        yield Run(
            "triage-test",
            f"qwen_{variant}_test",
            metrics,
            {"split": "test", "variant": variant, **params},
        )


def training(stem: str, data: dict) -> Iterator[Run]:
    """Hyperparameters and losses of the QLoRA training."""
    names = ("rank", "epochs", "learning_rate", "max_length", "seed")
    params = texts(data["configuration"], *names)
    params |= texts(data, "base_model", "base_model_revision", "dataset_revision")
    params |= texts(data, "gpu", "compute_dtype")
    metrics = flatten(data["train_metrics"]) | flatten(data["validation_metrics"])
    yield Run("qlora-training", stem, metrics | flatten({"rows": data["rows"]}), params)


def rag_modes(stem: str, data: dict) -> Iterator[Run]:
    """The retrieval modes on the shared questions."""
    for mode, groups in data["summary"].items():
        params = {"mode": mode, "top_k": str(data["top_k"])}
        yield Run("rag-comparison", f"{stem}_{mode}", flatten(groups), params)


def rag_vector(stem: str, data: dict) -> Iterator[Run]:
    """The document search strategies on the pilot questions."""
    params = texts(data, "corpus_version", "embedding", "top_k", "candidates")
    for strategy, scores in data["strategies"].items():
        yield Run(
            "rag-vector-pilot",
            f"{stem}_{strategy}",
            flatten(scores),
            {"strategy": strategy, **params},
        )


def rag_graph(stem: str, data: dict) -> Iterator[Run]:
    """The graph search on the reference questions."""
    metrics = flatten(data["summary"]) | flatten(data["by_category"])
    yield Run("rag-graph", stem, metrics, {"mode": "graph"})


def serving(stem: str, data: dict) -> Iterator[Run]:
    """Speed measures. Each list entry is named after the setting that changes."""
    metrics = flatten({k: data[k] for k in ("prefix_caching", "attention")})
    for section, setting in (("kv_cache", "new_tokens"), ("batching", "batch_size")):
        for entry in data[section]:
            metrics |= flatten(entry, f"{section}/{setting}_{entry[setting]}")
    params = texts(data, "model", "revision", "adapter", "gpu", "dtype")
    yield Run("inference-speed", stem, metrics, params)


def other(stem: str, data: dict) -> Iterator[Run]:
    """Agents, security and paired comparisons: every number of the file."""
    yield Run("agents-and-security", stem, flatten(data))


def reader(stem: str, data: dict) -> Callable[[str, dict], Iterator[Run]]:
    """Choose the function that understands a result file."""
    if stem == "qwen_qlora_test":
        return qlora_test
    if "train_metrics" in data:
        return training
    if "macro_f1" in data and "confusion_matrix" in data:
        return triage
    if "strategies" in data:
        return rag_vector
    if stem.startswith("rag_comparison"):
        return rag_modes
    if stem.startswith("graph_"):
        return rag_graph
    if stem.startswith("serving_"):
        return serving
    return other


def read_runs(path: Path) -> list[Run]:
    """Return the runs described by one result file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(reader(path.stem, data)(path.stem, data))


def digest(path: Path) -> str:
    """Identify a result by its content, whatever the line endings of the checkout."""
    content = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(content).hexdigest()


def record(results: list[Path], uri: str) -> tuple[int, int]:
    """Send the missing runs to MLflow. Return the added and skipped counts."""
    import mlflow

    mlflow.set_tracking_uri(uri)
    added = skipped = 0
    for path in results:
        source = digest(path)
        for run in read_runs(path):
            experiment = mlflow.set_experiment(run.experiment)
            known = mlflow.MlflowClient().search_runs(
                [experiment.experiment_id],
                f"tags.source_sha256 = '{source}' and tags.result = '{run.name}' "
                "and attributes.status = 'FINISHED'",
            )
            if known:
                skipped += 1
                continue
            tags = {
                "source_file": path.as_posix(),
                "source_sha256": source,
                "result": run.name,
                "mlflow.source.name": "scripts/track_experiments.py",
                "recorded": "imported from the committed result file",
            }
            with mlflow.start_run(run_name=run.name, tags=tags):
                mlflow.log_params(run.params)
                mlflow.log_metrics(run.metrics)
                mlflow.log_artifact(str(path))
            added += 1
    return added, skipped


def main() -> None:
    """Read the result files, then list the runs or send them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument(
        "--uri", default=os.environ.get("MLFLOW_TRACKING_URI", DEFAULT_URI)
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    results = sorted(args.results.glob("*.json"))
    if not results:
        raise SystemExit(f"No result file in {args.results}.")
    if args.dry_run:
        for path in results:
            for run in read_runs(path):
                print(f"{run.experiment:20} {run.name:40} {len(run.metrics)} metrics")
        return
    added, skipped = record(results, args.uri)
    print(f"{added} runs added, {skipped} already recorded.")


if __name__ == "__main__":
    main()
