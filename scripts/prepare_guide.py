"""Build the shared SOC triage dataset from the Microsoft GUIDE CSV files.

One GUIDE row is one piece of evidence. The model must classify incidents, so rows
are grouped by (OrgId, IncidentId) and summarised as a short text.

Usage:
    python scripts/prepare_guide.py --raw-dir PATH_TO_CSV --out datasets/processed/guide_v1
"""

import argparse
import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd

VERSION = "guide_v1"
SEED = 42
KEY = ["OrgId", "IncidentId"]
LABELS = ["BenignPositive", "FalsePositive", "TruePositive"]
TRAIN_PER_CLASS = 2000
VAL_SIZE = 500
TEST_SIZE = 500
SMOKE_SIZE = 20
TOP_VALUES = 5

# GUIDE replaces a missing value with one very frequent code. Keeping these codes
# would make unrelated incidents look connected to the same host, user or IP.
MISSING_CODES = {
    "DeviceId": 98799,
    "DeviceName": 153085,
    "IpAddress": 360606,
    "Url": 160396,
    "Sha256": 138268,
    "AccountSid": 441377,
    "AccountUpn": 673934,
    "AccountObjectId": 425863,
    "AccountName": 453297,
    "FileName": 289573,
    "FolderPath": 117668,
}
# IncidentGrade is the target and ActionGrouped/ActionGranular describe the response
# made after the investigation. Neither may reach the model or the knowledge graph.
FEATURES = [
    "AlertId",
    "Timestamp",
    "DetectorId",
    "AlertTitle",
    "Category",
    "MitreTechniques",
    "EntityType",
    "EvidenceRole",
    "SuspicionLevel",
    "LastVerdict",
]
KNOWN_VERDICTS = {"Suspicious", "Malicious", "NoThreatsFound"}
CHUNK_ROWS = 500_000


def read_chunks(path: Path, columns: list[str]) -> Iterator[pd.DataFrame]:
    """Read a large CSV in parts so that it never has to fit in memory."""
    text = ["Timestamp", "Category", "MitreTechniques", "EntityType"]
    text += ["EvidenceRole", "SuspicionLevel", "LastVerdict", "IncidentGrade"]
    types = {name: "string" for name in text if name in columns}
    return pd.read_csv(path, usecols=columns, dtype=types, chunksize=CHUNK_ROWS)


def list_incidents(path: Path) -> pd.DataFrame:
    """Return one sorted row per labelled incident."""
    parts = [
        chunk.dropna(subset=["IncidentGrade"]).drop_duplicates()
        for chunk in read_chunks(path, [*KEY, "IncidentGrade"])
    ]
    incidents = pd.concat(parts).drop_duplicates().sort_values(KEY)
    if incidents.duplicated(KEY).any():
        raise ValueError("An incident has several labels.")
    return incidents.reset_index(drop=True)


def choose_splits(train: pd.DataFrame, test: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Sample disjoint splits. The official test file only feeds our test split."""
    rng = np.random.default_rng(seed)
    pool = train.iloc[rng.permutation(len(train))]
    # Validation keeps the real class proportions, training is balanced.
    val = pool.iloc[:VAL_SIZE].assign(split="val")
    smoke = pool.iloc[VAL_SIZE : VAL_SIZE + SMOKE_SIZE].assign(split="smoke")
    rest = pool.iloc[VAL_SIZE + SMOKE_SIZE :]
    balanced = rest.groupby("IncidentGrade").head(TRAIN_PER_CLASS)
    balanced = balanced.assign(split="train")
    held_out = test.iloc[rng.permutation(len(test))[:TEST_SIZE]].assign(split="test")
    return pd.concat([balanced, val, smoke, held_out], ignore_index=True)


def load_rows(path: Path, chosen: pd.DataFrame) -> pd.DataFrame:
    """Load all the evidence rows of the chosen incidents."""
    columns = [*KEY, *FEATURES, *MISSING_CODES]
    parts = [
        chunk.merge(chosen[[*KEY, "split"]], on=KEY)
        for chunk in read_chunks(path, columns)
    ]
    rows = pd.concat(parts, ignore_index=True)
    for column, code in MISSING_CODES.items():
        rows[column] = rows[column].astype("Int64").mask(rows[column] == code)
    # A few verdicts contain unexpected hashed text.
    rows["LastVerdict"] = rows["LastVerdict"].where(
        rows["LastVerdict"].isin(KNOWN_VERDICTS)
    )
    return rows


def top(values: pd.Series) -> str:
    """Describe the most frequent values, with a stable order for equal counts."""
    counts = sorted(
        values.dropna().astype(str).value_counts().items(),
        key=lambda item: (-item[1], item[0]),
    )
    shown = ", ".join(f"{name} x{count}" for name, count in counts[:TOP_VALUES])
    extra = f", +{len(counts) - TOP_VALUES} more" if len(counts) > TOP_VALUES else ""
    return shown + extra if shown else "none"


def describe(rows: pd.DataFrame) -> str:
    """Summarise one incident without its label or any identifier of the incident."""
    alerts = rows.drop_duplicates("AlertId")
    techniques = alerts["MitreTechniques"].dropna().str.split(";").explode()
    times = pd.to_datetime(rows["Timestamp"], utc=True, format="ISO8601")
    hours = (times.max() - times.min()).total_seconds() / 3600
    return "\n".join(
        [
            f"Alerts: {len(alerts)}. Evidence items: {len(rows)}. "
            f"Duration: {hours:.1f} hours.",
            f"Categories: {top(alerts['Category'])}",
            f"MITRE techniques: {top(techniques)}",
            f"Detector codes: {top(alerts['DetectorId'])}",
            f"Alert title codes: {top(alerts['AlertTitle'])}",
            f"Entities: {top(rows['EntityType'])}",
            f"Roles: {top(rows['EvidenceRole'])}",
            f"Suspicion: {top(rows['SuspicionLevel'])}",
            f"Verdicts: {top(rows['LastVerdict'])}",
            f"Distinct hosts: {rows['DeviceId'].nunique()}. "
            f"Distinct users: {rows['AccountSid'].nunique()}. "
            f"Distinct IPs: {rows['IpAddress'].nunique()}.",
        ]
    )


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_outputs(chosen: pd.DataFrame, rows: pd.DataFrame, out: Path) -> dict:
    """Write one JSONL per split and the label-free evidence used by the graph."""
    out.mkdir(parents=True, exist_ok=True)
    rows = rows.sort_values([*KEY, "Timestamp", "AlertId"], kind="stable")
    texts = {key: describe(group) for key, group in rows.groupby(KEY)}
    info = {}
    for split, group in chosen.groupby("split", sort=False):
        path = out / f"{split}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            for item in group.itertuples():
                record = {
                    "uid": f"{item.OrgId}-{item.IncidentId}",
                    "split": split,
                    "text": texts[(item.OrgId, item.IncidentId)],
                    "label": item.IncidentGrade,
                }
                stream.write(json.dumps(record) + "\n")
        counts = group["IncidentGrade"].value_counts()
        info[path.name] = {
            "incidents": len(group),
            "labels": {label: int(counts.get(label, 0)) for label in LABELS},
            "sha256": sha256(path),
        }

    graph_path = out / "graph_evidence.csv"
    uid = rows["OrgId"].astype(str) + "-" + rows["IncidentId"].astype(str)
    graph = rows.drop(columns="IncidentId").assign(uid=uid)
    graph = graph[["uid", "split", *[c for c in graph if c not in ("uid", "split")]]]
    graph = graph.drop_duplicates()
    graph.to_csv(graph_path, index=False, lineterminator="\n")
    info[graph_path.name] = {"rows": len(graph), "sha256": sha256(graph_path)}
    return info


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument(
        "--out", type=Path, default=Path("datasets/processed") / VERSION
    )
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    sources = {
        "train": args.raw_dir / "GUIDE_Train.csv",
        "test": args.raw_dir / "GUIDE_Test.csv",
    }

    print("1/3 Listing incidents...", flush=True)
    incidents = {name: list_incidents(path) for name, path in sources.items()}
    chosen = choose_splits(incidents["train"], incidents["test"], args.seed)
    if chosen.duplicated(KEY).any():
        raise ValueError("An incident appears in several splits.")

    print("2/3 Loading evidence...", flush=True)
    is_test = chosen["split"] == "test"
    rows = pd.concat(
        [
            load_rows(sources["train"], chosen[~is_test]),
            load_rows(sources["test"], chosen[is_test]),
        ],
        ignore_index=True,
    )

    print("3/3 Writing files...", flush=True)
    manifest = {
        "version": VERSION,
        "seed": args.seed,
        "source": "Microsoft GUIDE (Kaggle)",
        "source_bytes": {p.name: p.stat().st_size for p in sources.values()},
        "features": FEATURES,
        "missing_codes": MISSING_CODES,
        "files": write_outputs(chosen, rows, args.out),
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(manifest["files"], indent=2))


if __name__ == "__main__":
    main()
