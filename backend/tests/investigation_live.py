"""Opt-in Y6.2 comparison between Neo4j and the original GUIDE train rows."""

import asyncio
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from demo_investigation import run
from scripts.investigation_references import TARGET

CSV = (
    Path(__file__).resolve().parents[2]
    / "datasets/processed/guide_v1/graph_evidence.csv"
)


def test_guide_timeline_and_links():
    anchor = "14-21517:670874"
    report = asyncio.run(run(anchor))
    assert len(report.correlations) == 3
    sources = {key for fact in report.facts for key in fact.evidence_ids}
    assert "ti:attack:T1595" in sources
    assert "attack:T1595:TA0043" in sources
    assert len(report.hypotheses) == 1
    assert set(report.hypotheses[0].evidence_ids) <= sources
    ids = {anchor, *(link.related_id for link in report.correlations)}
    rows = defaultdict(list)
    with CSV.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = f"{row['uid']}:{row['AlertId']}"
            if row["split"] == "train" and key in ids:
                assert row["OrgId"] == "14"
                rows[key].append(row)
    assert ids == set(rows) == {event.alert_id for event in report.timeline}
    for event in report.timeline:
        times = [
            datetime.fromisoformat(row["Timestamp"]) for row in rows[event.alert_id]
        ]
        assert (event.observed_at, event.last_seen) == (min(times), max(times))
    fields = {"user": "AccountSid", "host": "DeviceId", "ip": "IpAddress"}
    for link in report.correlations:
        expected = {}
        for kind, field in fields.items():
            shared = {row[field] for row in rows[anchor] if row[field]} & {
                row[field] for row in rows[link.related_id]
            }
            if shared:
                expected[kind] = (len(shared), "14:" + min(shared))
        assert expected == {
            item.kind: (item.shared_count, item.example_id) for item in link.links
        }


def test_trace_and_preview_match_the_report(capsys):
    report = asyncio.run(run("14-21517:670874", mode="preview", trace=True))
    output = capsys.readouterr()
    assert [
        line.split(" -> ")[0] for line in output.err.splitlines() if " -> " in line
    ] == ["knowledge_graph", "threat_intelligence", "timeline", "investigate"]
    assert not report.hypotheses
    context = json.loads(output.out)["user"]
    for field in ("timeline", "correlations", "facts"):
        assert context[field] == report.model_dump(mode="json")[field]


def test_reference_reports():
    """Check returned observations. Report retrieval omissions separately."""
    hits = total = checked = 0
    for line in TARGET.read_text(encoding="utf8").splitlines():
        case = json.loads(line)
        report = asyncio.run(run(case["alert_id"]))
        events = {e.alert_id: e for e in report.timeline}
        assert len(events) == len(report.timeline)
        links = {c.related_id: c for c in report.correlations}
        sources = {s for fact in report.facts for s in fact.evidence_ids}
        expected = set(case["expected_source_ids"])
        if missing := expected - sources:
            print(case["case_id"], sorted(missing))
        hits += len(expected & sources)
        total += len(expected)
        for item in [case, *case["expected_correlations"]]:
            if "related_id" in item:
                key = item["related_id"]
                if item["evidence_ids"][0] not in sources:
                    assert key not in links
                    continue
                link = links[key]
                assert link.anchor_id == case["alert_id"]
                assert link.evidence_ids == item["evidence_ids"]
                assert link.relation == item["relation"]
                assert link.start_offset_s == item["start_offset_s"]
                assert item["link"] in [v.model_dump() for v in link.links]
                checked += 1
            else:
                key = case["alert_id"]
            assert events[key].observed_at == datetime.fromisoformat(
                item["observed_at"]
            )
            assert events[key].last_seen == datetime.fromisoformat(item["last_seen"])
    print(f"Target sources {hits}/{total}, checked correlations {checked}")
    assert checked > 0
