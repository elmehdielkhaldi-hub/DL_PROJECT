"""Evaluate the fixed Y4 GUIDE cases against the local Neo4j graph."""

import argparse
import asyncio
import json
from pathlib import Path
from statistics import mean

from pydantic import BaseModel, Field

from app.rag.base import Retriever
from app.rag.graph import GraphRetriever
from demo_graph import demo_alert, local_driver

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "experiments/evaluation/guide_graph_v1.jsonl"
REPORT = ROOT / "experiments/results/graph_y4.json"


class Case(BaseModel):
    case_id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    alert_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    expected_source_ids: list[str] = Field(min_length=1)


def load_cases(path: Path) -> list[Case]:
    cases = []
    seen = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = Case.model_validate_json(line)
        ids = case.expected_source_ids
        if (
            case.case_id in seen
            or len(set(ids)) != len(ids)
            or not all(s.strip() for s in ids)
        ):
            raise ValueError(f"Duplicate case or invalid reference IDs: {case.case_id}")
        seen.add(case.case_id)
        cases.append(case)
    if len(cases) != 15:
        raise ValueError(f"Expected 15 Y4 cases, found {len(cases)}")
    return cases


def score(expected: set[str], ranked: list[str]) -> dict:
    """Count each expected ID once, without moving later hits up the list."""
    if not expected:
        raise ValueError("At least one expected source is required")
    top = ranked[:5]
    hits = expected.intersection(top)
    rank = next((i for i, s in enumerate(ranked, 1) if s in expected), None)
    return {
        "top_5": top,
        "missing_at_5": sorted(expected - hits),
        "recall_at_5": len(hits) / len(expected),
        "first_rank": rank,
        "first_hit": ranked[rank - 1] if rank else None,
        "rr": 1 / rank if rank else 0.0,
        "rr_at_5": 1 / rank if rank and rank <= 5 else 0.0,
    }


async def evaluate_case(retriever: Retriever, case: Case) -> dict:
    alert = demo_alert(case.alert_id)
    expected = set(case.expected_source_ids)
    depth = 5
    previous = []
    while True:
        result = await retriever.retrieve(alert, query=case.query, top_k=depth)
        ids = [item.source_id for item in result.evidence]
        if (
            result.mode != "graph"
            or len(ids) > depth
            or ids[: len(previous)] != previous
        ):
            raise ValueError(f"Inconsistent ranking for {case.case_id}")
        metrics = score(expected, ids)
        if metrics["first_rank"] or len(ids) < depth:
            return {**case.model_dump(), **metrics}
        # No hit yet. GraphRetriever returns a stable prefix of a finite ranking.
        previous = ids
        depth *= 2


def summarize(rows: list[dict]) -> dict:
    return {
        "questions": len(rows),
        "recall_at_5": mean(r["recall_at_5"] for r in rows),
        "mrr": mean(r["rr"] for r in rows),
        "mrr_at_5": mean(r["rr_at_5"] for r in rows),
    }


async def evaluate() -> dict:
    cases = load_cases(CASES)
    async with local_driver() as driver:
        async with driver.session(
            database="neo4j", default_access_mode="READ"
        ) as session:
            records = await session.run(
                "MATCH (:Incident {split:'train'})-[:CONTAINS]->(a:Alert {version:'guide_v1'}) "
                "WHERE a.id IN $ids RETURN DISTINCT a.id",
                ids=[c.alert_id for c in cases],
            )
            missing = {c.alert_id for c in cases} - set(await records.value())
            if missing:
                raise ValueError(f"Missing GUIDE training alerts: {sorted(missing)}")
        retriever = GraphRetriever(driver)
        rows = [await evaluate_case(retriever, c) for c in cases]
    return {
        "summary": summarize(rows),
        "by_category": {
            k: summarize([r for r in rows if r["category"] == k])
            for k in sorted({c.category for c in cases})
        },
        "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=REPORT)
    args = parser.parse_args()
    if args.out.resolve() == CASES.resolve():
        parser.error("Cannot overwrite the reference set")
    report = asyncio.run(evaluate())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for name, stats in {"all": report["summary"], **report["by_category"]}.items():
        print(
            f"{name:12} n={stats['questions']:2}  Recall@5={stats['recall_at_5']:.2%}  MRR={stats['mrr']:.4f}  MRR@5={stats['mrr_at_5']:.4f}"
        )
    print(args.out)


if __name__ == "__main__":
    main()
