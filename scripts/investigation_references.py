"""Build focused Y6 references independently of Neo4j, LangGraph and inference."""

import argparse
import csv
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "experiments/evaluation"
CSV = ROOT / "datasets/processed/guide_v1/graph_evidence.csv"
TARGET = DATA / "investigation_v1.jsonl"
FIELDS = {"user": "AccountSid", "ip": "IpAddress", "host": "DeviceId"}


def references(cases, rows):
    orgs = {case["alert_id"].split("-")[0] for case in cases}
    times = defaultdict(list)
    entities = defaultdict(lambda: defaultdict(set))
    techniques = defaultdict(set)
    for row in rows:
        org = row["OrgId"]
        if row["split"] != "train" or org not in orgs:
            continue
        key = row["uid"] + ":" + row["AlertId"]
        if not key.startswith(org + "-"):
            raise ValueError("Inconsistent GUIDE organization")
        stamp = datetime.fromisoformat(row["Timestamp"])
        if stamp.tzinfo is None:
            raise ValueError("Missing timezone")
        times[key].append(stamp.astimezone(UTC))
        techniques[key].update(row["MitreTechniques"].split(";"))
        for kind, field in FIELDS.items():
            if row[field]:
                entities[key][kind].add(org + ":" + row[field])

    for case in cases:
        anchor = case["alert_id"]
        kind = case["category"]
        start, end = min(times[anchor]), max(times[anchor])
        sources = case["expected_source_ids"]
        links = []
        if kind in FIELDS:
            for key in sorted(times):
                if key == anchor:
                    continue
                shared = entities[anchor][kind] & entities[key][kind]
                if not shared:
                    continue
                first, last = min(times[key]), max(times[key])
                links.append(
                    dict(
                        related_id=key,
                        evidence_ids=["guide:alert:" + key],
                        observed_at=first.isoformat(),
                        last_seen=last.isoformat(),
                        relation="before"
                        if last < start
                        else "after"
                        if first > end
                        else "overlap",
                        start_offset_s=(first - start).total_seconds(),
                        link=dict(
                            kind=kind, shared_count=len(shared), example_id=min(shared)
                        ),
                    )
                )
            if sorted(sources) != [item["evidence_ids"][0] for item in links]:
                raise ValueError("GUIDE neighbors differ from Y4: " + anchor)
        else:
            tech = sources[0].split(":")[1]
            if tech not in techniques[anchor] or not all(
                s.startswith(f"attack:{tech}:") for s in sources
            ):
                raise ValueError("Unexpected ATT&CK reference: " + anchor)
            sources = [*sources, "ti:attack:" + tech]
        yield {
            **case,
            "expected_source_ids": sources,
            "observed_at": start.isoformat(),
            "last_seen": end.isoformat(),
            "expected_correlations": links,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    cases = [
        json.loads(line)
        for line in (DATA / "guide_graph_v1.jsonl")
        .read_text(encoding="utf8")
        .splitlines()
    ]
    with CSV.open(encoding="utf-8-sig", newline="") as stream:
        text = "".join(
            json.dumps(case, ensure_ascii=False) + "\n"
            for case in references(cases, csv.DictReader(stream))
        )
    if args.write:
        TARGET.write_text(text, encoding="utf8", newline="\n")
    elif TARGET.read_text(encoding="utf8") != text:
        raise SystemExit("Y6 reference mismatch")
    print(f"{len(cases)} GUIDE train cases OK")


if __name__ == "__main__":
    main()
