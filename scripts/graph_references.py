"""Rebuild the Y4 reference set from GUIDE and ATT&CK, without running retrieval."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict

from scripts.check_graph_evidence import inspect_evidence
from scripts.import_graph import ROOT, VERSION, build_graph, load_catalog

DATA = ROOT / "datasets/processed/guide_v1"
OUTPUT = ROOT / "experiments/evaluation/guide_graph_v1.jsonl"
CSV_HASH = "a6aecfc88f5240728766080a8f18c4ef28d15ff18676f9ae42553ea8f33a4607"
FIELDS = {"user": "AccountSid", "ip": "IpAddress", "host": "DeviceId"}
QUESTIONS = {
    "user": [
        "Quelles autres alertes partagent un compte avec cette alerte ?",
        "Retrouve les alertes liées au même utilisateur.",
        "Quelles autres alertes ont au moins un compte en commun avec celle-ci ?",
    ],
    "ip": [
        "Quelle autre alerte partage une adresse IP avec cette alerte ?",
        "Quelles alertes retrouve-t-on autour des mêmes adresses IP ?",
        "Liste les autres alertes associées à au moins une IP commune.",
    ],
    "host": [
        "Quelle autre alerte concerne la même machine ?",
        "Quelles autres alertes concernent un appareil commun ?",
        "Retrouve les alertes qui partagent au moins une machine avec cette alerte.",
    ],
    "tactic": [
        "À quelle tactique MITRE est associée la technique de cette alerte ?",
        "Quels objectifs ATT&CK sont associés à la technique signalée ?",
        "Quelles tactiques correspondent à la technique annotée dans GUIDE ?",
    ],
    "mitigation": [
        "Quelle mesure MITRE est associée à la technique de cette alerte ?",
        "Quelles protections ATT&CK répertorie-t-il pour la technique observée ?",
        "Liste les mesures de protection associées à cette technique dans ATT&CK.",
    ],
}


def index_rows(rows):
    alerts = {}
    postings = defaultdict(set)
    for row in rows:
        if row["split"] != "train":
            continue
        aid = f"{row['uid']}:{row['AlertId']}"
        values = alerts.setdefault(aid, defaultdict(set))
        for kind, column in FIELDS.items():
            if value := row[column].strip():
                key = f"{row['OrgId']}:{value}"
                values[kind].add(key)
                postings[kind, key].add(aid)
        values["techniques"].update(
            t.strip() for t in row["MitreTechniques"].split(";") if t.strip()
        )
    return alerts, postings


def neighbors(aid, kind, values, postings):
    matches = defaultdict(list)
    for entity in sorted(values.get(kind, ())):
        for other in postings[kind, entity]:
            if other != aid:
                matches[other].append(entity)
    return {f"guide:alert:{other}": matches[other] for other in sorted(matches)}


def generate():
    inspect_evidence(DATA)
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    if (
        manifest["files"]["graph_evidence.csv"]["sha256"] != CSV_HASH
        or VERSION != "20.1"
    ):
        raise ValueError("Unexpected reference dataset or ATT&CK version")
    with (DATA / "graph_evidence.csv").open(encoding="utf-8-sig", newline="") as stream:
        alerts, postings = index_rows(csv.DictReader(stream))
    nodes, edges = build_graph(load_catalog())
    catalog = defaultdict(dict)
    for kind, label, pairs in [
        ("tactic", "Tactic", edges["PART_OF"]),
        ("mitigation", "Mitigation", [(t, m) for m, t in edges["MITIGATES"]]),
    ]:
        for technique, other in sorted(pairs):
            catalog[kind, technique][f"attack:{technique}:{other}"] = nodes[label][
                other
            ]["name"]

    excluded = set(sorted(alerts)[::400])
    order = sorted(
        alerts, key=lambda a: hashlib.sha256(("Y4-v1:" + a).encode()).digest()
    )
    used_orgs = {"0", "14"}
    used_techniques = set()
    for kind, prompts in QUESTIONS.items():
        sizes = (1, 2, 6) if kind == "mitigation" else (1, 2, 4)
        for n, (query, size) in enumerate(zip(prompts, sizes, strict=True), 1):
            for aid in order:
                org = aid.split("-")[0]
                if org in used_orgs or aid in excluded:
                    continue
                values = alerts[aid]
                if kind in FIELDS:
                    answers = neighbors(aid, kind, values, postings)
                    if len(answers) != size or any(
                        key.endswith(":" + aid.split(":")[1]) for key in answers
                    ):
                        continue
                    text = "Alertes liées et identifiants communs — " + " / ".join(
                        f"{key.removeprefix('guide:alert:')} ({', '.join(ids)})"
                        for key, ids in answers.items()
                    )
                else:
                    if len(values["techniques"]) != 1:
                        continue
                    technique = next(iter(values["techniques"]))
                    answers = catalog.get((kind, technique), {})
                    if len(answers) != size or technique in used_techniques:
                        continue
                    used_techniques.add(technique)
                    text = (
                        f"{technique} ({nodes['Technique'][technique]['name']}) — "
                        + " / ".join(
                            f"{key.split(':')[-1]} ({name})"
                            for key, name in answers.items()
                        )
                    )
                used_orgs.add(org)
                yield dict(
                    case_id=f"{kind}-{n:02}",
                    category=kind,
                    alert_id=aid,
                    query=query,
                    expected_source_ids=list(answers),
                    expected_answer=text,
                )
                break
            else:
                raise ValueError(f"No eligible alert for {kind} size {size}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Create the reference file if absent"
    )
    args = parser.parse_args()
    cases = list(generate())
    content = "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases)
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        with OUTPUT.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
    elif OUTPUT.read_text(encoding="utf-8") != content:
        parser.error("References differ from the pinned inputs")
    print(
        f"{len(cases)} cases, {sum(len(c['expected_source_ids']) for c in cases)} expected sources"
    )


if __name__ == "__main__":
    main()
