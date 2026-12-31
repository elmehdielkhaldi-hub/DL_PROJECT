"""Run the Y6 references through local Ollama, with no simulated fallback."""

import argparse
import asyncio
import json
from collections import Counter
from http.client import HTTPConnection
from pathlib import Path
from statistics import median
from time import perf_counter

from app.agents.investigation.prompt import VERSION, MAX_TOKENS
from app.inference.local_chat import LocalChatClient
from app.security.audit import redact
from app.security.output_guard import OutputRefused
from demo_investigation import run

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "experiments/evaluation/investigation_v1.jsonl"
MODEL = "qwen2.5:3b-instruct-q4_K_M"
PORT = 11434


def metadata():
    conn = HTTPConnection("127.0.0.1", PORT, timeout=10)
    try:
        conn.request("GET", "/api/tags")
        models = json.loads(conn.getresponse().read())["models"]
        for m in models:
            if m["name"].lower() == MODEL.lower():
                return {
                    "model": m["name"],
                    "digest": m["digest"],
                    "quantization": m["details"]["quantization_level"],
                    "prompt": VERSION,
                    "temperature": 0,
                    "max_tokens": MAX_TOKENS,
                }
        raise SystemExit(f"Run ollama pull {MODEL} first")
    finally:
        conn.close()


class Recorder(LocalChatClient):
    prompt_data = None
    response = None

    async def generate(self, prompt, **kwargs):
        self.prompt_data = json.loads(prompt)
        raw = await super().generate(prompt, **kwargs)
        self.response = redact(raw)
        return raw


async def evaluate(case, meta):
    client = Recorder(meta["model"], port=PORT, timeout_s=300)
    row = {"case_id": case["case_id"], **meta}
    start = perf_counter()
    try:
        report = await run(case["alert_id"], mode="qwen", client=client)
        row["status"] = "accepted" if report.hypotheses else "no_evidence"
    except OutputRefused as exc:
        row.update(status="refused", reason=str(exc))
    except Exception as exc:
        row.update(status="error", reason=type(exc).__name__)
    row.update(
        seconds=round(perf_counter() - start, 3),
        context=client.prompt_data,
        response=client.response,
    )
    return row


def metrics(case, row):
    facts = (row["context"] or {}).get("facts", [])
    available = {key for fact in facts for key in fact["evidence_ids"]}
    targets = set(case["expected_source_ids"])
    try:
        answer = json.loads(row["response"])
    except (TypeError, ValueError):
        answer = None
    ids = answer.get("evidence_ids") if isinstance(answer, dict) else None
    valid_list = isinstance(ids, list) and all(
        isinstance(s, str) and s.strip() for s in ids
    )
    citations = set(ids) if valid_list else set()
    return {
        "case_id": case["case_id"],
        "status": row["status"],
        "reason": row.get("reason"),
        "seconds": row["seconds"],
        "json_object": isinstance(answer, dict),
        "targets": len(targets),
        "retrieved_targets": len(targets & available),
        "citations": len(citations),
        "available_citations": len(citations & available),
        "target_citations": len(citations & targets & available),
        "all_citations_available": bool(citations) and citations <= available,
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--summary", action="store_true", help="Summarize saved runs without inference"
    )
    parser.add_argument(
        "--output", type=Path, help="Save metrics only, without model text"
    )
    args = parser.parse_args()
    meta = metadata()
    folder = ROOT / ".local/y66" / meta["digest"] / VERSION
    folder.mkdir(parents=True, exist_ok=True)
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf8").splitlines()]
    results = []
    for case in cases:
        path = folder / (case["case_id"] + ".json")
        row = json.loads(path.read_text(encoding="utf8")) if path.exists() else None
        if row and (
            row["case_id"] != case["case_id"]
            or any(row[k] != v for k, v in meta.items())
        ):
            raise SystemExit("Cached run metadata mismatch")
        if args.summary or (row and row["status"] != "error"):
            if not row:
                raise SystemExit("Missing case: " + case["case_id"])
            results.append(metrics(case, row))
            continue
        row = await evaluate(case, meta)
        results.append(metrics(case, row))
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf8")
        tmp.replace(path)
        print(
            row["case_id"],
            row["status"],
            row["seconds"],
            row.get("reason", ""),
            flush=True,
        )
    durations = [
        r["seconds"] for r in results if r["status"] in {"accepted", "refused"}
    ]
    summary = {
        **meta,
        "split": "train",
        "counts": dict(Counter(r["status"] for r in results)),
        "median_seconds": median(durations) if durations else None,
        **{
            k: sum(r[k] for r in results)
            for k in (
                "json_object",
                "targets",
                "retrieved_targets",
                "citations",
                "available_citations",
                "target_citations",
                "all_citations_available",
            )
        },
    }
    print(json.dumps(summary, indent=2))
    if args.output:
        with args.output.open("x", encoding="utf8") as file:
            json.dump({**summary, "cases": results}, file, indent=2)
            file.write("\n")
    if any(r["status"] == "error" for r in results):
        raise SystemExit("Technical errors recorded. Re-run to retry these cases.")


if __name__ == "__main__":
    asyncio.run(main())
