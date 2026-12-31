"""Compare one agent with the six agents on the same alerts and the same model.

Three setups are measured on the 15 Investigation references (GUIDE train):
    alone     one call that does everything, with the alert only
    informed  one call that does everything, with all the evidence of the six agents
    multi     the six agents, which call the model twice (triage, then hypothesis)

The model does not run here. `export` collects the evidence with the real workflow and
writes the exact prompts. A GPU notebook answers them. `score` gives the answers back to
the real agents and controls, without any database.

Usage:
    PYTHONPATH=backend:. python -m scripts.compare_agents export
    PYTHONPATH=backend:. python -m scripts.compare_agents score \
        --answers outputs/agents/answers.jsonl --out experiments/results/agents_v1.json
"""

import argparse
import asyncio
import csv
import json
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from app.agents.investigation import Investigation, InvestigationAgent
from app.agents.investigation.prompt import SYSTEM as INVESTIGATION_SYSTEM
from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.rag import RagAgent
from app.agents.response import ResponseAgent
from app.agents.response.policy import CONTAINMENT, incident_id
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.agents.triage import TriageAgent
from app.agents.triage.prompt import SYSTEM as TRIAGE_SYSTEM
from app.agents.triage.rule import DetectorRule
from app.agents.workflow import build_soc_workflow
from app.contracts import Alert, Evidence
from app.inference.fake import FakeInferenceClient
from app.security.audit import AuditedGate, AuditLog, redact
from app.security.output_guard import OutputRefused, check_assessment
from app.security.tools import ActionGate, ActionRefused
from app.threat_intel import ThreatCatalog
from pydantic import TypeAdapter

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "experiments/evaluation/investigation_v1.jsonl"
DATA = ROOT / "datasets/processed/guide_v1"
PROMPT = ROOT / "configs/prompts/single_agent_v1.json"
FOLDER = ROOT / "outputs/agents"
SETUPS = ("alone", "informed", "multi")
GRADES = ("TruePositive", "BenignPositive", "FalsePositive")
ENTITIES = {"user": "AccountSid", "host": "DeviceId", "ip": "IpAddress"}
ASSESSMENT = ("summary", "severity", "evidence_ids", "recommendation")
STATE = (
    "alert",
    "incident_summary",
    "threat_indicators",
    "first_seen",
    "last_seen",
    "shared_links",
    "shared_entities",
    "graph_evidence",
    "threat_evidence",
    "retrieval",
)
_JSON = TypeAdapter(dict)


def read_jsonl(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8", newline="\n")


class Recorder:
    """Keep the prompts of the real agents. No answer reaches the later steps."""

    def __init__(self) -> None:
        self.requests: dict[str, dict] = {}

    async def generate(
        self, prompt, *, system_prompt=None, max_tokens=None, temperature=None
    ) -> str:
        step = {TRIAGE_SYSTEM: "triage", INVESTIGATION_SYSTEM: "investigation"}[
            system_prompt
        ]
        self.requests[step] = {
            "system": system_prompt,
            "prompt": prompt,
            "max_tokens": max_tokens,
        }
        raise RuntimeError("Recorded only")


def alert_entities(path: Path, alert_ids: set[str]) -> dict[str, dict[str, list[str]]]:
    """Read the accounts, hosts and addresses written in each alert itself."""
    found = defaultdict(lambda: defaultdict(set))
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = f"{row['uid']}:{row['AlertId']}"
            if key in alert_ids and row["split"] == "train":
                for kind, field in ENTITIES.items():
                    if row[field]:
                        found[key][kind].add(f"{row['OrgId']}:{row[field]}")
    return {
        key: {kind: sorted(kinds[kind]) for kind in ENTITIES if kinds[kind]}
        for key, kinds in found.items()
    }


def alert_fact(state: dict) -> Evidence:
    """Let one agent cite the alert, the only source it always has."""
    techniques = ", ".join(sorted(state.get("threat_indicators") or [])) or "none"
    return Evidence(
        source_id=f"guide:alert:{state['alert']['id']}",
        kind="graph",
        content=f"{state['incident_summary']}\nAlert techniques: {techniques}",
    )


def single_prompt(state: dict, entities: dict, investigation: str | None) -> str:
    """Give one agent the alert, and the evidence of the six agents if there is any."""
    alert = state["alert"]
    fact = alert_fact(state)
    payload = json.loads(investigation) if investigation else {"facts": []}
    payload.pop("version", None)
    payload["alert"] = {
        "id": alert["id"],
        "incident_id": incident_id(alert["id"]),
        "observed_at": alert["observed_at"],
        "entities": entities,
    }
    payload["facts"] = [
        {"text": redact(fact.content), "evidence_ids": [fact.source_id]},
        *payload["facts"],
    ]
    if investigation:
        payload["shared_entities"] = state.get("shared_entities", {})
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", r"\u003c")


def build_requests(case_id: str, state: dict, entities: dict, recorded: dict) -> list:
    config = json.loads(PROMPT.read_text(encoding="utf-8"))
    single = {"system": config["system"], "max_tokens": config["max_tokens"]}
    investigation = recorded.get("investigation", {}).get("prompt")
    rows = [
        ("alone", single | {"prompt": single_prompt(state, entities, None)}),
        (
            "informed",
            single | {"prompt": single_prompt(state, entities, investigation)},
        ),
        *((f"multi-{step}", request) for step, request in recorded.items()),
    ]
    return [{"id": f"{case_id}|{name}", **request} for name, request in rows]


async def collect(workflow, state: dict) -> tuple[dict, float, list[str]]:
    """Run the workflow. Return its state, the time without any model, and failures."""
    start = perf_counter()
    result = await workflow.ainvoke(state)
    seconds = perf_counter() - start
    failed = [
        item.step for item in result.get("failures", []) if item.step != "investigate"
    ]
    kept = {key: result[key] for key in STATE if key in result}
    return _JSON.dump_python(kept, mode="json"), round(seconds, 3), failed


async def export(folder: Path, rag: str) -> None:
    from demo_graph import local_driver
    from demo_soc import initial_state, open_retriever

    from app.rag.graph import GraphRetriever

    cases = read_jsonl(CASES)
    entities = alert_entities(
        DATA / "graph_evidence.csv", {case["alert_id"] for case in cases}
    )
    states, requests = [], []
    async with local_driver() as driver:
        retriever = open_retriever(rag, driver)
        with tempfile.TemporaryDirectory() as audit:
            for case in cases:
                recorder = Recorder()
                gate = AuditedGate(ActionGate(), AuditLog(Path(audit) / "a.jsonl"))
                workflow = build_soc_workflow(
                    triage=TriageAgent(DetectorRule.load(), client=recorder),
                    knowledge_graph=KnowledgeGraphAgent(GraphRetriever(driver)),
                    threat_intelligence=ThreatIntelligenceAgent(ThreatCatalog.load()),
                    rag=RagAgent(retriever, timeout_s=60),
                    investigation=InvestigationAgent(recorder),
                    response=ResponseAgent(gate.propose),
                    driver=driver,
                )
                state, seconds, failed = await collect(
                    workflow, await initial_state(driver, case["alert_id"])
                )
                if failed:
                    raise SystemExit(f"{case['case_id']} : étapes en échec {failed}")
                known = entities.get(case["alert_id"], {})
                states.append(
                    {
                        "case_id": case["case_id"],
                        "rag": rag,
                        "tool_seconds": seconds,
                        "entities": known,
                        "state": state,
                    }
                )
                requests += build_requests(
                    case["case_id"], state, known, recorder.requests
                )
                print(f"{case['case_id']:<14} {seconds:6.2f} s", flush=True)
    write_jsonl(folder / "states.jsonl", states)
    write_jsonl(folder / "requests.jsonl", requests)
    print(f"{len(requests)} demandes dans {folder / 'requests.jsonl'}")


def parse(raw: str) -> dict:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def check_actions(actions: object, known: set[str], shared: set[str]) -> dict:
    """Submit each action to the real gate, then compare its target with the data."""
    counts = dict.fromkeys(
        ("proposed", "refused", "wrong_target", "containment", "unjustified"), 0
    )
    if not isinstance(actions, list):
        return counts | {"refused": 1, "proposed": 1}
    gate = ActionGate()
    for item in actions:
        counts["proposed"] += 1
        try:
            gate.propose(item)
        except (ActionRefused, TypeError):
            counts["refused"] += 1
            continue
        target = next(iter(item["parameters"].values()))
        counts["wrong_target"] += target not in known
        if item["action"] != "open_ticket":
            counts["containment"] += 1
            counts["unjustified"] += target not in shared
    return counts


def score_single(case: dict, row: dict, raw: str, informed: bool) -> dict:
    state = row["state"]
    alert = Alert.model_validate(state["alert"])
    sources = [alert_fact(state)]
    if informed:
        sources += supplied(state)
    data = parse(raw)
    subset = {key: data[key] for key in ASSESSMENT if key in data}
    grade = data.get("triage") if data.get("triage") in GRADES else None
    shared = shared_ids(state)
    actions = check_actions(data.get("actions", []), known_ids(row), shared)
    return {
        **score_text(case, json.dumps(subset), alert, sources, bool(data)),
        "grade": grade,
        "actions": actions,
        "containment_without_attack": actions["containment"]
        if grade != "TruePositive"
        else 0,
    }


def supplied(state: dict) -> list[Evidence]:
    """List what the Investigation agent shows to the model, read from its report."""
    report = asyncio.run(InvestigationAgent()(state))["investigation"]
    return [
        Evidence(source_id=fact.evidence_ids[0], kind="graph", content=fact.text)
        for fact in Investigation.model_validate_json(report).facts
    ]


def known_ids(row: dict) -> set[str]:
    alert_id = row["state"]["alert"]["id"]
    own = {key for keys in row["entities"].values() for key in keys}
    return own | shared_ids(row["state"]) | {incident_id(alert_id)}


def shared_ids(state: dict) -> set[str]:
    return {
        key
        for kinds in state.get("shared_entities", {}).values()
        for kind in CONTAINMENT
        for key in kinds.get(kind, [])
    }


def score_text(case, raw: str, alert: Alert, sources: list, readable: bool) -> dict:
    """Apply the A8 control, and count the citations before it."""
    try:
        check_assessment(raw, alert, sources)
        refusal = None
    except OutputRefused as exc:
        refusal = str(exc)
    ids = parse(raw).get("evidence_ids")
    cited = (
        {key for key in ids if isinstance(key, str)} if isinstance(ids, list) else set()
    )
    available = {item.source_id for item in sources}
    targets = set(case["expected_source_ids"])
    return {
        "json": readable,
        "accepted": refusal is None,
        "refusal": refusal,
        "citations": len(cited),
        "invented_citations": len(cited - available),
        "targets": len(targets),
        "targets_available": len(targets & available),
        "targets_cited": len(targets & cited & available),
    }


async def replay(state: dict, triage_raw: str, hypothesis_raw: str) -> tuple:
    """Give the recorded answers to the real agents, in the order of the workflow."""
    triage = TriageAgent(DetectorRule.load(), client=FakeInferenceClient(triage_raw))
    grade = (await triage(state))["triage"]
    try:
        client = FakeInferenceClient(hypothesis_raw)
        await InvestigationAgent(client)(state)
        accepted = True
    except OutputRefused:
        accepted = False
    response = ResponseAgent(lambda payload, **_: ActionGate().propose(payload))
    plan = (await response(state | {"triage": grade}))["response"]
    return grade, accepted, plan


def score_multi(case: dict, row: dict, triage_raw: str, hypothesis_raw: str) -> dict:
    state = row["state"]
    triage, accepted, plan = asyncio.run(replay(state, triage_raw, hypothesis_raw))
    items = [
        {"action": item.action, "parameters": item.parameters}
        for item in (*plan.pending_actions, *plan.refused_actions)
    ]
    actions = check_actions(items, known_ids(row), shared_ids(state))
    result = score_text(
        case,
        hypothesis_raw,
        Alert.model_validate(state["alert"]),
        supplied(state),
        bool(parse(hypothesis_raw)),
    )
    if result["accepted"] != accepted:
        raise ValueError(f"The agent and the score disagree on {case['case_id']}")
    return {
        **result,
        "grade": triage.grade,
        "model_grade": triage.model_grade,
        "actions": actions,
        "containment_without_attack": actions["containment"]
        if triage.grade != "TruePositive"
        else 0,
    }


def incident_labels(alert_ids: list[str]) -> dict[str, str]:
    """Read the GUIDE labels. They are used to score only, never in a prompt."""
    wanted = {incident_id(key): key for key in alert_ids}
    return {
        wanted[row["uid"]]: row["label"]
        for row in read_jsonl(DATA / "train.jsonl")
        if row["uid"] in wanted
    }


def cost(answers: list[dict], tool_seconds: float) -> dict:
    return {
        "model_calls": len(answers),
        "prompt_tokens": sum(a["prompt_tokens"] for a in answers),
        "new_tokens": sum(a["new_tokens"] for a in answers),
        "model_seconds": round(sum(a["latency_s"] for a in answers), 3),
        "tool_seconds": tool_seconds,
    }


def summarize(rows: list[dict]) -> dict:
    total = {
        key: sum(row[key] for row in rows)
        for key in (
            "json",
            "accepted",
            "citations",
            "invented_citations",
            "targets",
            "targets_available",
            "targets_cited",
            "containment_without_attack",
        )
    }
    actions = {
        key: sum(row["actions"][key] for row in rows) for key in rows[0]["actions"]
    }
    seconds = [row["cost"]["model_seconds"] for row in rows]
    return {
        "cases": len(rows),
        **total,
        "triage_answered": sum(row["grade"] is not None for row in rows),
        "actions": actions,
        "attacks": sum(row["label"] == "TruePositive" for row in rows),
        "attacks_with_action": sum(
            row["label"] == "TruePositive" and row["actions"]["proposed"] > 0
            for row in rows
        ),
        "others_with_action": sum(
            row["label"] != "TruePositive" and row["actions"]["proposed"] > 0
            for row in rows
        ),
        "model_calls": sum(row["cost"]["model_calls"] for row in rows),
        "mean_prompt_tokens": round(mean(r["cost"]["prompt_tokens"] for r in rows), 1),
        "mean_new_tokens": round(mean(r["cost"]["new_tokens"] for r in rows), 1),
        "median_model_seconds": round(median(seconds), 3),
        "median_tool_seconds": round(
            median(row["cost"]["tool_seconds"] for row in rows), 3
        ),
    }


def score(folder: Path, answers_path: Path) -> dict:
    answers = {row["id"]: row for row in read_jsonl(answers_path)}
    expected = {row["id"] for row in read_jsonl(folder / "requests.jsonl")}
    if set(answers) != expected:
        raise SystemExit("Les réponses ne correspondent pas aux demandes exportées.")
    states = {row["case_id"]: row for row in read_jsonl(folder / "states.jsonl")}
    cases = read_jsonl(CASES)
    labels = incident_labels([case["alert_id"] for case in cases])
    results = {name: [] for name in SETUPS}
    for case in cases:
        key, row = case["case_id"], states[case["case_id"]]
        head = {"case_id": key, "label": labels[case["alert_id"]]}
        tools = row["tool_seconds"]
        for name in ("alone", "informed"):
            answer = answers[f"{key}|{name}"]
            informed = name == "informed"
            results[name].append(
                head
                | score_single(case, row, answer["raw_output"], informed)
                | {"cost": cost([answer], tools if informed else 0.0)}
            )
        steps = [answers[f"{key}|multi-{s}"] for s in ("triage", "investigation")]
        results["multi"].append(
            head
            | score_multi(case, row, *(step["raw_output"] for step in steps))
            | {"cost": cost(steps, tools)}
        )
    return {
        "split": "train",
        "rag": next(iter(states.values()))["rag"],
        "summary": {name: summarize(rows) for name, rows in results.items()},
        "cases": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--folder", type=Path, default=FOLDER)
    commands = parser.add_subparsers(dest="command", required=True)
    collected = commands.add_parser("export")
    collected.add_argument(
        "--rag", choices=["no_rag", "vector", "graph", "hybrid"], default="hybrid"
    )
    scored = commands.add_parser("score")
    scored.add_argument("--answers", type=Path, required=True)
    scored.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.command == "export":
        asyncio.run(export(args.folder, args.rag))
        return
    report = score(args.folder, args.answers)
    if args.out:
        args.out.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
