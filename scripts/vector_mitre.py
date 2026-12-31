"""Extract published MITRE technique metadata and linked defensive guidance."""

import json
from collections import defaultdict

from app.rag.vector.corpus import VectorDocument


def mitre_documents(content: bytes, version: str) -> list[VectorDocument]:
    """Convert the approved Enterprise bundle into one document per active technique."""
    bundle = json.loads(content)
    if bundle["type"] != "bundle":
        raise ValueError("Expected an Enterprise ATT&CK STIX bundle.")
    objects = {
        entry["id"]: entry
        for entry in bundle["objects"]
        if not entry.get("revoked") and not entry.get("x_mitre_deprecated")
    }
    collections = {
        (item["name"], item["x_mitre_version"])
        for item in objects.values()
        if item["type"] == "x-mitre-collection"
    }
    if ("Enterprise ATT&CK", version.removeprefix("ATT&CK ")) not in collections:
        raise ValueError(
            "The MITRE collection version differs from the approved release."
        )

    guidance = defaultdict(set)
    # Use defensive links from STIX. Procedure examples and software objects
    # are outside the document scope of this SOC retrieval corpus.
    link_types = {
        "mitigates": "course-of-action",
        "detects": "x-mitre-detection-strategy",
    }
    for entry in objects.values():
        if entry["type"] != "relationship":
            continue
        link = entry["relationship_type"]
        source = objects.get(entry["source_ref"])
        if link not in link_types or not source or source["type"] != link_types[link]:
            continue
        description = source.get("description", "").strip()
        text = f"{source['name']}: {description}" if description else source["name"]
        guidance[entry["target_ref"]].add((link, text))

    documents = []
    for item in objects.values():
        if item["type"] != "attack-pattern":
            continue
        reference = next(
            r for r in item["external_references"] if r["source_name"] == "mitre-attack"
        )
        technique = reference["external_id"]
        tactics = sorted(
            {phase["phase_name"] for phase in item.get("kill_chain_phases", [])}
        )
        platform = ", ".join(sorted(item.get("x_mitre_platforms", [])))
        sections = [
            f"MITRE ATT&CK technique {technique}. Tactics: {', '.join(tactics)}. Platforms: {platform}."
        ]
        sections.extend(
            f"{link}: {text}" for link, text in sorted(guidance[item["id"]])
        )
        documents.append(
            VectorDocument(
                id=f"mitre-{technique.lower().replace('.', '-')}",
                title=f"{technique} {item['name']}",
                source_url=reference["url"],
                source_version=version,
                text="\n\n".join(sections),
            )
        )
    return sorted(documents, key=lambda document: document.id)
