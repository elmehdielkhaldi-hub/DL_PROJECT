"""Build the GUIDE train graph without reading classification labels."""

import csv
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .check_graph_evidence import inspect_evidence
else:
    from check_graph_evidence import inspect_evidence

ENTITIES = {
    "User": ("AccountSid", "account_sid"),
    "IP": ("IpAddress", "ip_code"),
    "Host": ("DeviceId", "device_id"),
}
LABELS = ("Incident", "Alert", *ENTITIES)
ATTRS = {
    "Category": "categories",
    "AlertTitle": "title_codes",
    "DetectorId": "detector_codes",
}


def project(rows):
    """Aggregate evidence by incident-scoped alert and organization-scoped entity."""
    nodes = {label: {} for label in LABELS}
    roles = {label: defaultdict(set) for label in ENTITIES}
    for row in rows:
        if row["split"] != "train":
            continue
        uid, org, code = row["uid"], row["OrgId"], row["AlertId"]
        key = f"{uid}:{code}"
        nodes["Incident"][uid] = dict(id=uid, org_id=org, split="train")
        timestamp = datetime.fromisoformat(row["Timestamp"])
        if timestamp.tzinfo is None:
            raise ValueError("Expected a timezone in GUIDE timestamps")
        stamp = timestamp.astimezone(timezone.utc).isoformat()
        if key not in nodes["Alert"]:
            nodes["Alert"][key] = dict(
                id=key,
                uid=uid,
                alert_id=code,
                org_id=org,
                first_seen=stamp,
                last_seen=stamp,
                technique_ids=set(),
                **{prop: set() for prop in ATTRS.values()},
            )
        alert = nodes["Alert"][key]
        alert["first_seen"] = min(stamp, alert["first_seen"])
        alert["last_seen"] = max(stamp, alert["last_seen"])
        for col, prop in ATTRS.items():
            if row[col]:
                alert[prop].add(row[col])
        for token in row["MitreTechniques"].split(";"):
            token = token.strip()
            if token:
                if not re.fullmatch(r"T[0-9]{4}(?:\.[0-9]{3})?", token):
                    raise ValueError("Invalid technique ID")
                alert["technique_ids"].add(token)
        for label, (col, prop) in ENTITIES.items():
            value = row[col].strip()
            if value:
                entity = f"{org}:{value}"
                nodes[label][entity] = {"id": entity, "org_id": org, prop: value}
                evidence_roles = roles[label][key, entity]
                if row["EvidenceRole"]:
                    evidence_roles.add(row["EvidenceRole"])
    for alert in nodes["Alert"].values():
        for field in (*ATTRS.values(), "technique_ids"):
            alert[field] = sorted(alert[field])
    return nodes, roles


def prepare(directory: Path):
    """Verify all splits, then project only training rows."""
    print(inspect_evidence(directory))
    with (directory / "graph_evidence.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        nodes, roles = project(csv.DictReader(stream, strict=True))
    if not nodes["Incident"]:
        raise ValueError("Empty training split")
    print({k: len(v) for k, v in nodes.items()})
    print("INVOLVES", {k: len(v) for k, v in roles.items()})
    return nodes, roles


def write_guide(session, nodes, roles):
    """Commit bounded, retryable batches. Never create or update MITRE nodes."""
    known = set(
        session.run(
            "MATCH (t:Technique {source:'MITRE ATT&CK Enterprise'}) RETURN t.id"
        ).value()
    )
    if not known:
        raise ValueError("Import ATT&CK first")
    uses = [
        {"a": a["id"], "b": t}
        for a in nodes["Alert"].values()
        for t in a["technique_ids"]
    ]
    print("Unmatched technique IDs:", sorted({r["b"] for r in uses} - known))
    uses = [r for r in uses if r["b"] in known]
    totals = Counter()

    def batch(tx, query, rows):
        result = tx.run(
            "UNWIND $rows AS row " + query + " RETURN count(*) AS n", rows=rows
        )
        if result.single(strict=True)["n"] != len(rows):
            raise ValueError("Missing, duplicate or conflicting GUIDE match")
        counts = result.consume().counters
        return dict(
            nodes_created=counts.nodes_created,
            relationships_created=counts.relationships_created,
        )

    def send(query, rows):
        for start in range(0, len(rows), 500):
            totals.update(
                session.execute_write(batch, query, rows[start : start + 500])
            )

    for label in LABELS:
        send(
            f"MERGE (n:{label} {{id:row.id}}) ON CREATE SET n.source='GUIDE', n.version='guide_v1' "
            "WITH n,row WHERE n.source='GUIDE' AND n.version='guide_v1' SET n += row",
            list(nodes[label].values()),
        )

    def relate(start, kind, end, rows):
        extra = ", r.roles=row.roles" if kind == "INVOLVES" else ""
        send(
            f"MATCH (a:{start} {{id:row.a}}) MATCH (b:{end} {{id:row.b}}) "
            f"MERGE (a)-[r:{kind}]->(b) SET r.source='GUIDE', r.version='guide_v1'"
            + extra,
            rows,
        )

    relate(
        "Incident",
        "CONTAINS",
        "Alert",
        [{"a": a["uid"], "b": a["id"]} for a in nodes["Alert"].values()],
    )
    for label in ENTITIES:
        relate(
            "Alert",
            "INVOLVES",
            label,
            [
                {"a": a, "b": b, "roles": sorted(values)}
                for (a, b), values in roles[label].items()
            ],
        )
    relate("Alert", "USES", "Technique", uses)
    print("USES", len(uses))
    return dict(totals)
