"""Build the small local threat intelligence catalog from pinned official files."""

import argparse
import json
import re
from pathlib import Path

from app.security.rag_integrity import build_manifest
from scripts.import_graph import (
    FILE,
    KEV_REV,
    KEV_VERSION,
    ROOT,
    VERSION,
    load_catalog,
    verified_bytes,
)

OUTPUT = ROOT / "backend/app/threat_intel/data"
KEV_FILE = FILE.parent / f"kev-{KEV_REV}.json"
KEV_URL = (
    f"https://raw.githubusercontent.com/cisagov/kev-data/{KEV_REV}/"
    "known_exploited_vulnerabilities.json"
)
KEV_SHA256 = "995789d1d2691cf7b98643f2a1bf927ad3aeb4bc507d8ffbdd6b7907c1268bd1"
SOURCES = {"attack.json": "mitre_attack", "kev.json": "cisa_kev"}
USERS = {"intrusion-set": "groups", "malware": "malware"}


def _external_id(obj: dict) -> tuple[str, str]:
    ref = next(
        r for r in obj["external_references"] if r["source_name"] == "mitre-attack"
    )
    return ref["external_id"], ref["url"]


def build_attack(objects: list[dict]) -> dict:
    """Keep each active technique with the groups and malware documented as users."""
    active = {
        o["id"]: o
        for o in objects
        if not o.get("revoked") and not o.get("x_mitre_deprecated")
    }
    techniques = {}
    for obj in active.values():
        if obj["type"] == "attack-pattern":
            key, url = _external_id(obj)
            techniques[key] = {
                "name": obj["name"],
                "url": url,
                "groups": set(),
                "malware": set(),
            }
    for obj in active.values():
        if obj["type"] != "relationship" or obj["relationship_type"] != "uses":
            continue
        user, target = active.get(obj["source_ref"]), active.get(obj["target_ref"])
        if (
            user
            and target
            and user["type"] in USERS
            and target["type"] == "attack-pattern"
        ):
            entry = techniques[_external_id(target)[0]]
            entry[USERS[user["type"]]].add((_external_id(user)[0], user["name"]))
    for entry in techniques.values():
        for field in USERS.values():
            entry[field] = [f"{name} ({key})" for key, name in sorted(entry[field])]
    return {
        "source": "MITRE ATT&CK Enterprise",
        "version": VERSION,
        "notice": "© The MITRE Corporation. Reproduced and distributed with the permission of The MITRE Corporation.",
        "techniques": dict(sorted(techniques.items())),
    }


def build_kev(catalog: dict) -> dict:
    """Keep the fields used by the agent for every known exploited vulnerability."""
    records = catalog["vulnerabilities"]
    if catalog["catalogVersion"] != KEV_VERSION or len(records) != catalog["count"]:
        raise ValueError("Unexpected KEV version or count")
    entries = {}
    for item in records:
        key = item["cveID"]
        if not re.fullmatch(r"CVE-\d{4}-\d{4,}", key) or key in entries:
            raise ValueError(f"Invalid or duplicate CVE: {key}")
        entries[key] = {
            "name": item["vulnerabilityName"],
            "vendor": item["vendorProject"],
            "product": item["product"],
            "date_added": item["dateAdded"],
            "ransomware": item["knownRansomwareCampaignUse"] == "Known",
            "required_action": item["requiredAction"],
            "cwes": sorted(set(item.get("cwes", []))),
        }
    return {
        "source": "CISA KEV",
        "version": KEV_VERSION,
        "vulnerabilities": dict(sorted(entries.items())),
    }


def _write(path: Path, data: dict) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    attack = build_attack(load_catalog())
    kev = build_kev(json.loads(verified_bytes(KEV_FILE, KEV_URL, KEV_SHA256)))
    _write(out / "attack.json", attack)
    _write(out / "kev.json", kev)
    _write(out / "manifest.json", build_manifest(out, SOURCES))
    print(f"{len(attack['techniques'])} techniques, {len(kev['vulnerabilities'])} CVEs")


if __name__ == "__main__":
    main()
