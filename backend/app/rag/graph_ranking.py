"""Deterministic graph ranking. Scores are local priorities, not probabilities."""

import re

from app.contracts import Evidence

_TERMS = {
    "user": {
        "user",
        "users",
        "account",
        "accounts",
        "compte",
        "comptes",
        "utilisateur",
        "utilisateurs",
    },
    "ip": {"ip", "ips"},
    "host": {"host", "hosts", "machine", "machines", "device", "devices"},
    "technique": {
        "technique",
        "techniques",
        "tactic",
        "tactics",
        "tactique",
        "tactiques",
    },
    "mitigation": {
        "mitigation",
        "mitigations",
        "mesure",
        "mesures",
        "protection",
        "protections",
    },
}


def preferences(query: str) -> list[str]:
    """Only pass allowlisted categories to the parameterized query."""
    words = set(re.findall(r"\w+", query.casefold()))
    return [kind for kind, terms in _TERMS.items() if words & terms]


def rank_evidence(
    groups: list[list[tuple[Evidence, bool]]], top_k: int
) -> list[Evidence]:
    """Interleave ranked families, giving explicit matches double weight."""
    candidates = []
    for group in groups:
        for position, (item, matched) in enumerate(group, start=1):
            score = (2.0 if matched else 1.0) / position
            candidates.append(item.model_copy(update={"score": score}))
    # Stable sort preserves family priority for ties.
    candidates.sort(key=lambda item: item.score, reverse=True)
    return candidates[:top_k]
