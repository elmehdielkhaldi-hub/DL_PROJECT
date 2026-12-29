"""Check the A5 agent on every GUIDE training alert that has a technique."""

import argparse
import asyncio
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median

from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.threat_intel import ThreatCatalog
from demo_graph import demo_alert
from scripts.import_graph import ROOT, load_catalog

EVIDENCE = ROOT / "datasets/processed/guide_v1/graph_evidence.csv"
REPORT = ROOT / "experiments/results/threat_intel_a5.json"


def read_alerts(path: Path) -> dict[str, list[str]]:
    """Map each training alert to its distinct annotated techniques."""
    alerts: dict[str, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["split"] == "train":
                found = alerts.setdefault(f"{row['uid']}:{row['AlertId']}", {})
                for key in row["MitreTechniques"].split(";"):
                    if key.strip():
                        found[key.strip()] = None
    return {key: list(value) for key, value in alerts.items()}


def count_users(objects: list[dict]) -> dict[str, Counter]:
    """Recount technique users from raw STIX, separately from the builder."""
    alive = [
        o
        for o in objects
        if not (o.get("revoked", False) or o.get("x_mitre_deprecated", False))
    ]
    names = {
        o["id"]: next(
            r["external_id"]
            for r in o["external_references"]
            if r["source_name"] == "mitre-attack"
        )
        for o in alive
        if o["type"] == "attack-pattern"
    }
    alive_ids = {o["id"] for o in alive}
    pairs = {
        (o["source_ref"], o["target_ref"])
        for o in alive
        if o["type"] == "relationship"
        and o["relationship_type"] == "uses"
        and o["source_ref"] in alive_ids
        and o["target_ref"] in names
    }
    counts = {"groups": Counter(), "malware": Counter()}
    for source, target in pairs:
        kind = source.split("--")[0]
        if kind == "intrusion-set":
            counts["groups"][names[target]] += 1
        elif kind == "malware":
            counts["malware"][names[target]] += 1
    return counts


async def evaluate() -> dict:
    alerts = read_alerts(EVIDENCE)
    annotated = {key: value for key, value in alerts.items() if value}
    catalog = ThreatCatalog.load()
    agent = ThreatIntelligenceAgent(catalog, top_k=20)
    full = partial = none = 0
    unknown: Counter = Counter()
    for key, techniques in annotated.items():
        state = {"alert": demo_alert(key), "threat_indicators": techniques}
        update = await agent(state)
        cited = [
            e.source_id.removeprefix("ti:attack:") for e in update["threat_evidence"]
        ]
        missing = update["threat_unknown"]
        if sorted(cited + missing) != sorted(techniques):
            raise ValueError(f"Lost or invented technique for {key}")
        if any(f"[ti:attack:{t}]" not in update["threat_summary"] for t in cited):
            raise ValueError(f"Missing citation for {key}")
        unknown.update(missing)
        full += not missing
        partial += bool(missing and cited)
        none += not cited
    counts = count_users(load_catalog())
    entries = catalog._attack["techniques"]
    differences = [
        key
        for key, entry in entries.items()
        for field in ("groups", "malware")
        if len(entry[field]) != counts[field][key]
    ]
    distinct = {t for techniques in annotated.values() for t in techniques}
    known = sorted(distinct - set(unknown))
    sizes = [len(value) for value in annotated.values()]
    return {
        "alerts_train": len(alerts),
        "alerts_with_technique": len(annotated),
        "alerts_all_techniques_found": full,
        "alerts_some_techniques_found": partial,
        "alerts_no_technique_found": none,
        "alerts_with_several_techniques": sum(n > 1 for n in sizes),
        "max_techniques_per_alert": max(sizes),
        "distinct_techniques": len(distinct),
        "distinct_found": len(known),
        "distinct_unknown": dict(unknown.most_common()),
        "known_without_group": sum(not entries[t]["groups"] for t in known),
        "groups_per_known_technique": {
            "mean": round(mean(len(entries[t]["groups"]) for t in known), 2),
            "median": median(len(entries[t]["groups"]) for t in known),
        },
        "count_differences_with_stix": differences,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=REPORT)
    out = parser.parse_args().out
    report = asyncio.run(evaluate())
    out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
