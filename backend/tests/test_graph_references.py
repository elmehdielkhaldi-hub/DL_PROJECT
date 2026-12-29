"""Check the frozen reference set without access to private GUIDE files."""

import json
from collections import Counter

from scripts.graph_references import OUTPUT, QUESTIONS, index_rows, neighbors


def test_frozen_reference_cases():
    cases = [
        json.loads(line) for line in OUTPUT.read_text(encoding="utf-8").splitlines()
    ]
    assert Counter(c["category"] for c in cases) == {k: 3 for k in QUESTIONS}
    assert len({c["case_id"] for c in cases}) == 15
    orgs = {c["alert_id"].split("-")[0] for c in cases}
    assert len(orgs) == 15 and orgs.isdisjoint({"0", "14"})
    assert sum(len(c["expected_source_ids"]) for c in cases) == 37
    for c in cases:
        sources = c["expected_source_ids"]
        assert c["query"] and c["expected_answer"]
        assert sources and len(sources) == len(set(sources))
        assert "guide:alert:" + c["alert_id"] not in sources
        prefix = {"tactic": "attack:T", "mitigation": "attack:T"}.get(
            c["category"], "guide:alert:" + c["alert_id"].split("-")[0] + "-"
        )
        assert all(s.startswith(prefix) for s in sources)


def test_neighbors_respect_scope_and_deduplicate():
    row = dict(
        uid="1-2",
        OrgId="1",
        AlertId="5",
        AccountSid="3",
        IpAddress="",
        DeviceId="",
        MitreTechniques="",
        split="train",
    )
    other = dict(row, uid="1-3", AlertId="6")
    alerts, postings = index_rows(
        [
            row,
            other,
            other,
            dict(row, uid="2-2", OrgId="2"),
            dict(row, AlertId="7", split="val"),
        ]
    )
    assert neighbors("1-2:5", "user", alerts["1-2:5"], postings) == {
        "guide:alert:1-3:6": ["1:3"]
    }
    assert not neighbors("1-2:5", "host", alerts["1-2:5"], postings)
