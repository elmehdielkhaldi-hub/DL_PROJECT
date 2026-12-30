"""Run the four retrieval modes on the same frozen questions and score them."""

import argparse
import asyncio
import json
import os
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from typing import Literal

from app.contracts import Evidence, RetrievalMode
from app.rag.base import Retriever
from app.rag.graph import GraphRetriever
from app.rag.hybrid import HybridRetriever
from app.rag.no_rag import NoRagRetriever
from demo_graph import demo_alert, local_driver
from pydantic import BaseModel, ConfigDict, Field

from scripts.hybrid_rag import document_retriever
from scripts.import_graph import ROOT
from scripts.rag_comparison_cases import OUTPUT as CASES
from scripts.vector_sources import DEFAULT_PROCESSED

REPORT = ROOT / "experiments/results/rag_comparison_v1.json"
TOP_K = 5
GROUPS = ("graph", "documents", "both")


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    case_id: str = Field(min_length=1)
    group: Literal["graph", "documents", "both"]
    alert_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    expected_source_ids: list[str] = Field(min_length=1)


def load_cases(path: Path) -> list[Case]:
    lines = path.read_text(encoding="utf-8").splitlines()
    cases = [Case.model_validate_json(line) for line in lines if line.strip()]
    if len({case.case_id for case in cases}) != len(cases) or not cases:
        raise ValueError("Missing or duplicate cases")
    return cases


def source_key(item: Evidence) -> str:
    """Score a passage by its document: the references name pages, not chunks."""
    if item.kind == "vector":
        return item.source_id.rsplit(":", 1)[0]
    return item.source_id


def score(expected: list[str], ranked: list[str]) -> dict:
    """Keep the displayed ranks, so repeated passages of a page use up places."""
    top = ranked[:TOP_K]
    wanted = set(expected)
    rank = next((n for n, key in enumerate(top, 1) if key in wanted), None)
    kinds = {key.split(":")[0] == "vector" for key in wanted}
    found = {key.split(":")[0] == "vector" for key in wanted.intersection(top)}
    return {
        "recall_at_5": len(wanted.intersection(top)) / len(wanted),
        "rr_at_5": 1 / rank if rank else 0.0,
        # True when each source expected for this question gave a relevant item.
        "all_sources_found": found == kinds,
    }


def summarize(rows: list[dict]) -> dict:
    return {
        "questions": len(rows),
        "recall_at_5": round(mean(row["recall_at_5"] for row in rows), 4),
        "mrr_at_5": round(mean(row["rr_at_5"] for row in rows), 4),
        "all_sources_found": sum(row["all_sources_found"] for row in rows),
    }


async def run_mode(
    mode: RetrievalMode, retriever: Retriever, cases: list[Case]
) -> tuple[list[dict], float]:
    """Return one row per question and the median search time in milliseconds."""
    # The first search loads caches, so it is not timed.
    await retriever.retrieve(
        demo_alert(cases[0].alert_id), query=cases[0].query, top_k=TOP_K
    )
    rows, times = [], []
    for case in cases:
        start = perf_counter()
        result = await retriever.retrieve(
            demo_alert(case.alert_id), query=case.query, top_k=TOP_K
        )
        times.append((perf_counter() - start) * 1000)
        if result.mode != mode or len(result.evidence) > TOP_K:
            raise ValueError(f"Invalid {mode} result for {case.case_id}")
        ranked = [source_key(item) for item in result.evidence]
        rows.append(
            {
                "case_id": case.case_id,
                "group": case.group,
                "retrieved": [item.source_id for item in result.evidence],
                **score(case.expected_source_ids, ranked),
            }
        )
    return rows, median(times)


def build_report(results: dict[str, list[dict]]) -> dict:
    """Report groups separately. A run without retrieval has no ranking to score."""
    modes = {}
    for mode, rows in results.items():
        if mode == "no_rag":
            if any(row["retrieved"] for row in rows):
                raise ValueError("No-RAG returned evidence")
            modes[mode] = {"questions": len(rows), "evidence": 0}
            continue
        modes[mode] = {
            group: summarize([row for row in rows if row["group"] == group])
            for group in GROUPS
        } | {"all": summarize(rows)}
    return {
        "top_k": TOP_K,
        "summary": modes,
        "cases": {mode: rows for mode, rows in results.items() if mode != "no_rag"},
    }


async def compare(
    args: argparse.Namespace, cases: list[Case]
) -> tuple[dict, dict[str, float]]:
    documents = document_retriever(args)
    async with local_driver() as driver:
        async with driver.session(default_access_mode="READ") as session:
            records = await session.run(
                "MATCH (a:Alert) WHERE a.id IN $ids RETURN DISTINCT a.id",
                ids=[case.alert_id for case in cases],
            )
            missing = {case.alert_id for case in cases} - set(await records.value())
        if missing:
            raise ValueError(f"Missing GUIDE alerts: {sorted(missing)}")
        graph = GraphRetriever(driver)
        retrievers: dict[RetrievalMode, Retriever] = {
            "no_rag": NoRagRetriever(),
            "vector": documents,
            "graph": graph,
            "hybrid": HybridRetriever(documents, graph, candidates=args.candidates),
        }
        results, times = {}, {}
        for mode, retriever in retrievers.items():
            results[mode], times[mode] = await run_mode(mode, retriever, cases)
    return build_report(results), times


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--out", type=Path, default=REPORT)
    parser.add_argument("--candidates", type=int, default=25)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED)
    parser.add_argument(
        "--url", default=os.environ.get("CHROMA_URL", "http://127.0.0.1:8001")
    )
    parser.add_argument("--cache-dir", type=Path, default=Path(".local/models/vector"))
    parser.add_argument(
        "--lexical-dir", type=Path, default=Path(".local/indexes/vector")
    )
    args = parser.parse_args()
    if args.candidates < TOP_K:
        parser.error(f"--candidates must be at least {TOP_K}.")
    if args.out.resolve() == args.cases.resolve():
        parser.error("Cannot overwrite the questions")

    report, times = asyncio.run(compare(args, load_cases(args.cases)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for mode, groups in report["summary"].items():
        print(f"{mode}: median {times[mode]:.1f} ms")
        for group in (*GROUPS, "all") if mode != "no_rag" else ():
            print(f"  {group:10} {groups[group]}")


if __name__ == "__main__":
    main()
