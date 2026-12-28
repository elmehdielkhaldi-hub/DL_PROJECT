"""Detector rule: the most frequent training grade of the incident's main detector.

It reads one numeric code, so a text hidden in the incident cannot change it.
"""

import json
from pathlib import Path
from typing import Literal

Grade = Literal["BenignPositive", "FalsePositive", "TruePositive"]
DATA = Path(__file__).parent / "data" / "detector_rule.json"


class DetectorRule:
    """Read-only table built by scripts/build_triage_rule.py from GUIDE train."""

    def __init__(self, grades: dict[str, Grade]) -> None:
        self._grades = grades

    @classmethod
    def load(cls, path: Path = DATA) -> "DetectorRule":
        return cls(json.loads(path.read_text(encoding="utf-8"))["grades"])

    def grade(self, detector: str) -> Grade | None:
        """Return None for a detector that was never seen in training."""
        return self._grades.get(detector)
