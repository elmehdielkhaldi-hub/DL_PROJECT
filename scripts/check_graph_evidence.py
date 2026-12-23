"""Validate GUIDE evidence and measure alert coverage before Neo4j import."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

ENTITIES = {"AccountSid", "IpAddress", "DeviceId"}
FIELDS = ENTITIES | {"DeviceName"}
FORBIDDEN = {"IncidentGrade", "label", "ActionGrouped", "ActionGranular", "Usage"}


def inspect_evidence(directory: Path) -> dict:
    """Check guide_v1 integrity and count unique incident-alert pairs across splits."""
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    path = directory / "graph_evidence.csv"
    info = manifest["files"][path.name]
    if manifest["version"] != "guide_v1":
        raise ValueError("Expected guide_v1")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != info["sha256"]:
            raise ValueError("CSV SHA-256 mismatch")
    missing = {key: str(manifest["missing_codes"][key]) for key in FIELDS}
    incidents = {}
    alerts = defaultdict(set)
    occurrences = defaultdict(set)
    count = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        required = FIELDS | {"OrgId", "uid", "AlertId", "split", "MitreTechniques"}
        if (
            required - set(headers)
            or FORBIDDEN.intersection(headers)
            or len(headers) != len(set(headers))
        ):
            raise ValueError("Missing, forbidden or duplicate CSV columns")
        for count, row in enumerate(reader, 1):
            if None in row or None in row.values():
                raise ValueError(f"Malformed record {count}")
            org, uid, alert, split = (
                row[k] for k in ("OrgId", "uid", "AlertId", "split")
            )
            prefix, _, incident = uid.partition("-")
            if prefix != org or not all(v.isdecimal() for v in (org, incident, alert)):
                raise ValueError(f"Invalid identity at record {count}")
            if (
                split not in {"train", "val", "test", "smoke"}
                or incidents.setdefault(uid, split) != split
            ):
                raise ValueError(f"Invalid or inconsistent split at record {count}")
            present = alerts[uid, alert]
            occurrences[org, alert].add(uid)
            for key in FIELDS:
                value = row[key].strip()
                if value:
                    if value == missing[key] or not value.isdecimal():
                        raise ValueError(f"Invalid {key} at record {count}")
                    present.add(key)
    if not count or count != info["rows"]:
        raise ValueError("Empty CSV or row count mismatch")
    return {
        "rows": count,
        "incidents": len(incidents),
        "alerts": len(alerts),
        "multi_incident_alerts": sum(len(ids) > 1 for ids in occurrences.values()),
        "coverage_pct": {
            key: round(
                100 * sum(key in fields for fields in alerts.values()) / len(alerts), 2
            )
            for key in sorted(FIELDS)
        },
        "without_entity": sum(
            fields.isdisjoint(ENTITIES) for fields in alerts.values()
        ),
        "device_name_without_id": sum(
            "DeviceName" in fields and "DeviceId" not in fields
            for fields in alerts.values()
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, nargs="?", default=Path("datasets/processed/guide_v1")
    )
    args = parser.parse_args()
    try:
        print(json.dumps(inspect_evidence(args.directory), indent=2))
    except (OSError, ValueError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
