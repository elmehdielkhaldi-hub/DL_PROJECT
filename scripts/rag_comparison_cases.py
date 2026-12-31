"""Freeze the questions shared by the four retrieval modes, without any retrieval.

Three groups are kept apart, because a mode can only find what its source contains:
graph (the 15 Y4 questions), documents (the 12 Vector RAG pilot questions, each asked
during a GUIDE alert) and both (12 new questions answered by the two sources).
"""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from collections.abc import Iterator

from scripts import graph_references as y4
from scripts.check_graph_evidence import inspect_evidence
from scripts.import_graph import ROOT, build_graph, load_catalog
from scripts.vector_sources import (
    DEFAULT_MANIFEST,
    DEFAULT_PROCESSED,
    load_manifest,
    load_prepared_corpus,
)

DOCUMENT_CASES = ROOT / "datasets/evaluation/vector-rag-cases-v1.json"
OUTPUT = ROOT / "experiments/evaluation/rag_comparison_v1.jsonl"
SEED = "MA-RAG-v1:"
PER_KIND = 6
MAX_GRAPH_SOURCES = 4
QUESTIONS = {
    "mitigation": "Which mitigations does ATT&CK list for {id} {name}?",
    "tactic": "Which tactics does ATT&CK associate with {id} {name}?",
}


def document_id(technique: str) -> str:
    """Identify the ATT&CK page of a technique in the document corpus."""
    return f"vector:mitre-{technique.lower().replace('.', '-')}"


def attack_answers(edges: dict) -> dict:
    """List every tactic and mitigation of each technique in the ATT&CK catalog."""
    answers = defaultdict(list)
    for technique, tactic in sorted(edges["PART_OF"]):
        answers["tactic", technique].append(f"attack:{technique}:{tactic}")
    for mitigation, technique in sorted(edges["MITIGATES"]):
        answers["mitigation", technique].append(f"attack:{technique}:{mitigation}")
    return answers


def select_shared(alerts, order, answers, names, documents, used) -> Iterator[dict]:
    """Take one alert per organisation and technique, in a hash-based order."""
    techniques = set(used["techniques"])
    for kind, template in QUESTIONS.items():
        count = 0
        for alert_id in order:
            found = alerts[alert_id]["techniques"]
            org = alert_id.split("-")[0]
            if org in used["orgs"] or len(found) != 1:
                continue
            technique = next(iter(found))
            graph = answers.get((kind, technique), [])
            page = document_id(technique)
            if (
                technique in techniques
                or not 1 <= len(graph) <= MAX_GRAPH_SOURCES
                or page not in documents
            ):
                continue
            used["orgs"].add(org)
            techniques.add(technique)
            count += 1
            yield {
                "case_id": f"both-{kind}-{count:02}",
                "group": "both",
                "alert_id": alert_id,
                "query": template.format(id=technique, name=names[technique]),
                "expected_source_ids": [*graph, page],
            }
            if count == PER_KIND:
                break
        else:
            raise ValueError(f"Not enough eligible alerts for {kind}")


def generate() -> Iterator[dict]:
    inspect_evidence(y4.DATA)
    manifest = json.loads((y4.DATA / "manifest.json").read_text(encoding="utf-8"))
    if manifest["files"]["graph_evidence.csv"]["sha256"] != y4.CSV_HASH:
        raise ValueError("Unexpected GUIDE evidence")
    with (y4.DATA / "graph_evidence.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        alerts, _ = y4.index_rows(csv.DictReader(stream))
    nodes, edges = build_graph(load_catalog())
    names = {key: node["name"] for key, node in nodes["Technique"].items()}
    corpus = load_prepared_corpus(load_manifest(DEFAULT_MANIFEST), DEFAULT_PROCESSED)
    documents = {f"vector:{document.id}" for document in corpus.documents}

    graph_cases = [
        json.loads(line) for line in y4.OUTPUT.read_text(encoding="utf-8").splitlines()
    ]
    used = {"orgs": {"0", "14"}, "techniques": set()}
    for case in graph_cases:
        used["orgs"].add(case["alert_id"].split("-")[0])
        used["techniques"] |= {
            source.split(":")[1]
            for source in case["expected_source_ids"]
            if source.startswith("attack:")
        }
        yield {
            "case_id": f"graph-{case['case_id']}",
            "group": "graph",
            "alert_id": case["alert_id"],
            "query": case["query"],
            "expected_source_ids": case["expected_source_ids"],
        }

    order = sorted(
        alerts, key=lambda key: hashlib.sha256((SEED + key).encode()).digest()
    )
    shared = list(
        select_shared(alerts, order, attack_answers(edges), names, documents, used)
    )
    # The document questions need an alert for the graph, as in a real investigation.
    anchors = []
    for alert_id in order:
        org = alert_id.split("-")[0]
        if org not in used["orgs"] and alerts[alert_id]["techniques"]:
            used["orgs"].add(org)
            anchors.append(alert_id)
    cases = json.loads(DOCUMENT_CASES.read_text(encoding="utf-8"))
    for case, alert_id in zip(cases, anchors, strict=False):
        expected = [f"vector:{document}" for document in case["relevant"]]
        if not documents.issuperset(expected):
            raise ValueError(f"Unknown document in {case['id']}")
        yield {
            "case_id": f"documents-{case['id']}",
            "group": "documents",
            "alert_id": alert_id,
            "query": case["query"],
            "expected_source_ids": expected,
        }
    yield from shared


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Create the case file if absent"
    )
    args = parser.parse_args()
    cases = list(generate())
    content = "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases)
    if args.write:
        with OUTPUT.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
    elif OUTPUT.read_text(encoding="utf-8") != content:
        parser.error("Cases differ from the pinned inputs")
    print(f"{len(cases)} cases")


if __name__ == "__main__":
    main()
