"""Look up ATT&CK techniques and CVEs in checksummed local files, without network."""

import json
import re
from pathlib import Path
from typing import Literal

from app.contracts import Evidence
from app.security.rag_integrity import load_document, load_manifest

DATA = Path(__file__).with_name("data")
_INDICATOR = re.compile(
    r"(?<![A-Z0-9])(?:CVE-\d{4}-\d{4,}|T\d{4}(?:\.\d{3})?)(?![A-Z0-9]|\.\d)"
)
_KEV_URL = (
    "https://www.cisa.gov/known-exploited-vulnerabilities-catalog?search_api_fulltext="
)


class ThreatEvidence(Evidence):
    """Local extension until the team adds this kind to the shared contract."""

    kind: Literal["threat_intel"] = "threat_intel"
    url: str


def find_indicators(text: str) -> list[str]:
    """Extract distinct CVE and ATT&CK technique IDs in reading order."""
    return list(dict.fromkeys(_INDICATOR.findall(text.upper())))


def _users(names: list[str], singular: str, plural: str) -> str:
    if not names:
        return f"aucun {singular}"
    if len(names) == 1:
        return f"1 {singular}, {names[0]},"
    return f"{len(names)} {plural} (dont {names[0]})"


class ThreatCatalog:
    """Read-only catalog. Loading fails if a file does not match the manifest."""

    def __init__(self, attack: dict, kev: dict) -> None:
        self._attack = attack
        self._kev = kev

    @classmethod
    def load(cls, root: Path = DATA) -> "ThreatCatalog":
        manifest = load_manifest(root / "manifest.json")
        attack, kev = (
            json.loads(load_document(root, name, manifest).content)
            for name in ("attack.json", "kev.json")
        )
        return cls(attack, kev)

    def lookup(self, indicator: str) -> ThreatEvidence | None:
        """Return one cited observation, or None if the ID is not in the catalog."""
        if entry := self._kev["vulnerabilities"].get(indicator):
            return self._vulnerability(indicator, entry)
        if entry := self._attack["techniques"].get(indicator):
            return self._technique(indicator, entry)
        return None

    def is_ransomware_related(self, indicator: str) -> bool:
        entry = self._kev["vulnerabilities"].get(indicator)
        return bool(entry and entry["ransomware"])

    def _vulnerability(self, key: str, entry: dict) -> ThreatEvidence:
        ransomware = (
            "Une utilisation dans des campagnes de rançongiciel est connue."
            if entry["ransomware"]
            else "Aucune utilisation par un rançongiciel n’y est signalée."
        )
        weaknesses = (
            f" Faiblesses : {', '.join(entry['cwes'])}." if entry["cwes"] else ""
        )
        return ThreatEvidence(
            source_id=f"kev:{key}",
            content=(
                f"{key} ({entry['name']}) touche {entry['vendor']} {entry['product']}. "
                f"Elle figure depuis le {entry['date_added']} dans CISA KEV, qui recense "
                f"les failles déjà exploitées. {ransomware}{weaknesses} "
                f"Action demandée par CISA : « {entry['required_action']} »"
            ),
            url=_KEV_URL + key,
        )

    def _technique(self, key: str, entry: dict) -> ThreatEvidence:
        return ThreatEvidence(
            source_id=f"ti:attack:{key}",
            content=(
                f"MITRE ATT&CK {self._attack['version']} documente l’usage de {key} "
                f"({entry['name']}) par "
                f"{_users(entry['groups'], 'groupe d’attaquants', 'groupes d’attaquants')} "
                f"et {_users(entry['malware'], 'logiciel malveillant', 'logiciels malveillants').rstrip(',')}."
            ),
            url=entry["url"],
        )
