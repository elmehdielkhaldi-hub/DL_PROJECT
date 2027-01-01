"""Exercise the six-agent desk on one real GUIDE alert with an isolated audit log."""

import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from app.contracts import RetrievalMode
from app.desk.service import open_desk

ALERT = "507-58263:599600"
EXPECTED: dict[RetrievalMode, set[str]] = {
    "no_rag": set(),
    "vector": {"vector"},
    "graph": {"graph"},
    "hybrid": {"graph", "vector"},
}


async def check() -> None:
    """Require genuine model verdicts and the expected provenance in every mode."""
    desk = open_desk()
    if desk.model != "local":
        raise RuntimeError("Start the MA profile with SOC_MODEL=local")
    for mode, expected in EXPECTED.items():
        run = await desk.run(ALERT, restart=True, rag_mode=mode)
        sources = {item.source_id: item.kind for item in run.evidence}
        kinds = {sources[key] for key in run.rag_sources}
        print(
            json.dumps(
                {
                    "mode": mode,
                    "actual": run.rag_mode,
                    "sources": sorted(kinds),
                    "matches": len(run.rag_sources),
                    "duration_ms": run.duration_ms,
                    "model_grade": run.triage.model_grade,
                    "model_error": run.triage.model_error,
                    "failed_steps": [item.step for item in run.failures],
                }
            ),
            flush=True,
        )
        if run.failures or run.rag_mode != mode or kinds != expected:
            raise RuntimeError(f"Incomplete {mode} run")
        if not run.triage.model_grade or run.triage.model_error:
            raise RuntimeError("Missing or invalid local model verdict")
        if any(item.status != "pending" for item in run.actions):
            raise RuntimeError("Unexpected decision in an isolated run")
    desk.audit(ALERT)


if __name__ == "__main__":
    # Never restart an analyst's pending actions through the live HTTP endpoint.
    with TemporaryDirectory() as directory:
        os.environ["AUDIT_LOG"] = str(Path(directory) / "smoke.jsonl")
        asyncio.run(check())
