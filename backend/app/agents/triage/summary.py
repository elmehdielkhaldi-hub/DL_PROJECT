"""Accept only the structured GUIDE summary, so that no free text reaches the model."""

import re

CATEGORIES = (
    "Collection CommandAndControl CredentialAccess DefenseEvasion Discovery Execution "
    "Exfiltration Exploit Impact InitialAccess LateralMovement Malware Persistence "
    "PrivilegeEscalation Ransomware SuspiciousActivity UnwantedSoftware Weaponization"
).split()
ENTITIES = (
    "AzureResource Blob BlobContainer CloudApplication CloudLogonRequest "
    "CloudLogonSession File GenericEntity Ip Machine MailCluster MailMessage Mailbox "
    "Malware OAuthApplication Process RegistryKey RegistryValue SecurityGroup Url User"
).split()


def _list(value: str) -> str:
    item = rf"(?:{value}) x\d{{1,9}}"
    return rf"(?:none|{item}(?:, {item}){{0,4}}(?:, \+\d{{1,9}} more)?)"


# Same layout as `describe` in scripts/prepare_guide.py. Every value is a number,
# an ATT&CK ID or a word from a closed list.
_SUMMARY = re.compile(
    "\n".join(
        [
            r"Alerts: \d{1,9}\. Evidence items: \d{1,9}\. Duration: \d{1,9}\.\d hours\.",
            f"Categories: {_list('|'.join(CATEGORIES))}",
            f"MITRE techniques: {_list(r'T[0-9]{4}(?:[.][0-9]{3})?')}",
            f"Detector codes: {_list(r'\d{1,9}')}",
            f"Alert title codes: {_list(r'\d{1,9}')}",
            f"Entities: {_list('|'.join(ENTITIES))}",
            f"Roles: {_list('Impacted|Related')}",
            f"Suspicion: {_list('Incriminated|Suspicious')}",
            f"Verdicts: {_list('Malicious|NoThreatsFound|Suspicious')}",
            r"Distinct hosts: \d{1,9}\. Distinct users: \d{1,9}\. "
            r"Distinct IPs: \d{1,9}\.",
        ]
    ),
    re.ASCII,
)
_DETECTOR = re.compile(r"^Detector codes: (\d+)", re.MULTILINE | re.ASCII)


class SummaryRefused(ValueError):
    """The summary contains something else than the expected fields."""


def check_summary(text: object) -> str:
    """Return the summary unchanged, or raise if any character is unexpected."""
    if not isinstance(text, str) or not _SUMMARY.fullmatch(text):
        raise SummaryRefused("The incident summary is not a structured GUIDE summary.")
    return text


def main_detector(text: str) -> str:
    """Return the most frequent detector code, or an empty string."""
    match = _DETECTOR.search(text)
    return match.group(1) if match else ""
