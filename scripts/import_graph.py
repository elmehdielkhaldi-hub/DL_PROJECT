"""Load ATT&CK, KEV/CWE or verified GUIDE training data into the local Y2 graph."""

import argparse
import hashlib
import json
import os
import re
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

from neo4j import GraphDatabase, ManagedTransaction

if __package__:
    from . import guide_graph
else:
    import guide_graph

ROOT = Path(__file__).resolve().parents[1]
VERSION = "20.1"
SOURCE = "MITRE ATT&CK Enterprise"
FILE = ROOT / ".local" / "data" / f"enterprise-attack-{VERSION}.json"
URL = (
    "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/enterprise-attack/"
    + FILE.name
)
SHA256 = "539a843a7b53ed9749740b2123dddae3726b1a4831841c32aca740b011b910b5"
LABELS = {
    "attack-pattern": "Technique",
    "x-mitre-tactic": "Tactic",
    "course-of-action": "Mitigation",
    "malware": "Malware",
}
LINKS = {
    "PART_OF": ("Technique", "Tactic"),
    "MITIGATES": ("Mitigation", "Technique"),
    "USES": ("Malware", "Technique"),
}


KEV_REV = "b1ef00331a9d0310564b42d15796615e02b73a28"
KEV_VERSION = "2026.12.18"
CWE_VERSION = "5.1"
KEV_SOURCE = "CISA KEV"
KEV_LINKS = {"HAS_WEAKNESS": ("CVE", "CWE")}


def verified_bytes(path: Path, url: str, digest: str) -> bytes:
    """Fetch missing files and reject modified content before parsing."""
    if path.exists():
        data = path.read_bytes()
    else:
        with urlopen(url, timeout=90) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {path.name}. Import stopped.")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return data


def load_catalog() -> list[dict]:
    """Read the verified ATT&CK STIX bundle."""
    return json.loads(verified_bytes(FILE, URL, SHA256))["objects"]


def load_kev() -> tuple[dict, dict]:
    """Join the pinned CISA catalog with the official CWE XML dictionary."""
    catalog = json.loads(
        verified_bytes(
            FILE.parent / f"kev-{KEV_REV}.json",
            f"https://raw.githubusercontent.com/cisagov/kev-data/{KEV_REV}/known_exploited_vulnerabilities.json",
            "995789d1d2691cf7b98643f2a1bf927ad3aeb4bc507d8ffbdd6b7907c1268bd1",
        )
    )
    archive = verified_bytes(
        FILE.parent / f"cwec_v{CWE_VERSION}.xml.zip",
        f"https://cwe.mitre.org/data/xml/cwec_v{CWE_VERSION}.xml.zip",
        "e04ddb2205652ad60d85116333e20b88f136229b9207b34b6b43dcff15257a56",
    )
    with ZipFile(BytesIO(archive)) as bundle:
        root = ElementTree.fromstring(bundle.read(f"cwec_v{CWE_VERSION}.xml"))
    return build_kev(catalog, root)


def build_kev(catalog: dict, root: ElementTree.Element) -> tuple[dict, dict]:
    """Keep all KEV records and only explicitly referenced CWE entries."""
    if catalog["catalogVersion"] != KEV_VERSION or root.get("Version") != CWE_VERSION:
        raise ValueError("Unexpected KEV or CWE version")
    if len(catalog["vulnerabilities"]) != catalog["count"] or not catalog["count"]:
        raise ValueError("Invalid KEV count")
    dictionary = {}
    for kind, path in (
        ("Weakness", "./{*}Weaknesses/{*}Weakness"),
        ("Grouping", "./{*}Groupings/{*}Grouping"),
    ):
        for item in root.findall(path):
            number = item.attrib["ID"]
            key = f"CWE-{number}"
            if key in dictionary:
                raise ValueError(f"Duplicate CWE: {key}")
            dictionary[key] = dict(
                id=key,
                name=item.attrib["Name"],
                kind=kind,
                source="MITRE CWE",
                version=CWE_VERSION,
                url=f"https://cwe.mitre.org/data/definitions/{number}.html",
            )
    nodes = {"CVE": {}, "CWE": {}}
    pairs = set()
    for entry in catalog["vulnerabilities"]:
        key = entry["cveID"]
        if not re.fullmatch(r"CVE-[0-9]{4}-[0-9]{4,}", key) or key in nodes["CVE"]:
            raise ValueError(f"Invalid or duplicate CVE: {key}")
        nodes["CVE"][key] = dict(
            id=key,
            name=entry["vulnerabilityName"],
            vendor=entry["vendorProject"],
            product=entry["product"],
            date_added=entry["dateAdded"],
            required_action=entry["requiredAction"],
            url=f"https://www.cisa.gov/known-exploited-vulnerabilities-catalog?search_api_fulltext={key}",
        )
        for code in entry.get("cwes", []):
            if code not in dictionary:
                raise ValueError(f"Unresolved CWE: {code}")
            nodes["CWE"][code] = dictionary[code]
            pairs.add((key, code))
    return nodes, {"HAS_WEAKNESS": pairs}


def build_graph(objects: list[dict]) -> tuple[dict, dict]:
    """Map active STIX objects and supported directed links to external IDs."""
    active = [
        o for o in objects if not o.get("revoked") and not o.get("x_mitre_deprecated")
    ]
    nodes = {label: {} for label in LABELS.values()}
    edges = {kind: set() for kind in LINKS}
    refs = {}
    tactics = {}
    for obj in active:
        label = LABELS.get(obj["type"])
        if not label:
            continue
        ref = next(
            r
            for r in obj["external_references"]
            if r["source_name"] == "mitre-attack" and r.get("external_id")
        )
        key = ref["external_id"]
        if key in nodes[label]:
            raise ValueError(f"Duplicate {label} id: {key}")
        nodes[label][key] = {
            "id": key,
            "name": obj["name"],
            "url": ref.get("url"),
            "stix_id": obj["id"],
        }
        refs[obj["id"]] = (label, key)
        if label == "Tactic":
            tactics[obj["x_mitre_shortname"]] = key
    for obj in active:
        if obj["type"] == "attack-pattern":
            for phase in obj.get("kill_chain_phases", []):
                if phase["kill_chain_name"] == "mitre-attack":
                    edges["PART_OF"].add(
                        (refs[obj["id"]][1], tactics[phase["phase_name"]])
                    )
        elif obj["type"] == "relationship":
            kind = obj["relationship_type"].upper()
            start = refs.get(obj["source_ref"])
            end = refs.get(obj["target_ref"])
            if (
                start
                and end
                and kind in ("MITIGATES", "USES")
                and LINKS[kind] == (start[0], end[0])
            ):
                edges[kind].add((start[1], end[1]))
    return nodes, edges


def write_graph(
    tx: ManagedTransaction, nodes: dict, edges: dict, kev: bool = False
) -> dict:
    """Run parameterized batches in one transaction using fixed schema names."""
    totals = {"nodes_created": 0, "relationships_created": 0}
    links = KEV_LINKS if kev else LINKS

    def send(query: str, rows: list[dict]) -> None:
        for offset in range(0, len(rows), 500):
            batch = rows[offset : offset + 500]
            result = tx.run(
                "UNWIND $rows AS row " + query + " RETURN count(*) AS n",
                rows=batch,
                source=KEV_SOURCE if kev else SOURCE,
                version=KEV_VERSION if kev else VERSION,
            )
            if result.single(strict=True)["n"] != len(batch):
                raise ValueError("Missing or duplicate graph match")
            counters = result.consume().counters
            totals["nodes_created"] += counters.nodes_created
            totals["relationships_created"] += counters.relationships_created

    for label in ("CVE", "CWE") if kev else LABELS.values():
        send(
            f"MERGE (n:{label} {{id: row.id}}) SET n += row, n.source=coalesce(row.source,$source), n.version=coalesce(row.version,$version)",
            list(nodes[label].values()),
        )
    for kind, (start, end) in links.items():
        send(
            f"MATCH (a:{start} {{id: row.a}}) MATCH (b:{end} {{id: row.b}}) "
            f"MERGE (a)-[r:{kind}]->(b) SET r.source=$source, r.version=$version",
            [{"a": a, "b": b} for a, b in sorted(edges[kind])],
        )
    return totals


def main() -> None:
    """Preview the catalog by default. Write only with --apply."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--catalog", choices=["attack", "kev", "guide"], default="attack"
    )
    parser.add_argument("--apply", action="store_true", help="Write to local Neo4j")
    args = parser.parse_args()
    if args.catalog == "guide":
        nodes, roles = guide_graph.prepare(ROOT / "datasets/processed/guide_v1")
        if args.apply:
            apply_graph(nodes, roles, "guide")
        return
    kev = args.catalog == "kev"
    nodes, edges = load_kev() if kev else build_graph(load_catalog())
    if kev:
        print(KEV_SOURCE, KEV_VERSION, "MITRE CWE", CWE_VERSION)
        print(
            "CVEs without CWE:",
            len(nodes["CVE"]) - len({a for a, b in edges["HAS_WEAKNESS"]}),
        )
    else:
        print(SOURCE, VERSION)
    print({k: len(v) for k, v in (nodes | edges).items()})
    if not args.apply:
        return
    apply_graph(nodes, edges, args.catalog)


def apply_graph(nodes, edges, catalog):
    """Check uniqueness constraints before writing to local Neo4j."""
    config = {}
    if (ROOT / ".env").exists():
        config = dict(
            line.split("=", 1)
            for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
            if line.startswith("NEO4J_") and "=" in line
        )
    config.update({k: v for k, v in os.environ.items() if k.startswith("NEO4J_")})
    uri = "bolt://127.0.0.1:" + config.get("NEO4J_BOLT_PORT", "7687")
    auth = (config.get("NEO4J_USERNAME", "neo4j"), config["NEO4J_PASSWORD"])
    with (
        GraphDatabase.driver(uri, auth=auth) as driver,
        driver.session(database="neo4j") as session,
    ):
        constraints = session.run(
            "SHOW CONSTRAINTS YIELD type, labelsOrTypes, properties WHERE type='UNIQUENESS' AND properties=['id'] RETURN labelsOrTypes[0] AS label"
        )
        required = set(nodes)
        if catalog == "guide":
            required.add("Technique")
        if required - set(constraints.value("label")):
            raise ValueError("Apply scripts/graph_constraints.cypher first")
        if catalog == "guide":
            print(guide_graph.write_guide(session, nodes, edges))
        else:
            print(session.execute_write(write_graph, nodes, edges, catalog == "kev"))


if __name__ == "__main__":
    main()
