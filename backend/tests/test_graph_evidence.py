"""Exercise the graph preflight on synthetic evidence only."""

import hashlib
import json
from pathlib import Path

import pytest

from scripts.check_graph_evidence import inspect_evidence


def sample(folder: Path, extra: str = "") -> Path:
    path = folder / "graph_evidence.csv"
    path.write_text(
        "uid,OrgId,AlertId,split,AccountSid,IpAddress,DeviceId,DeviceName,MitreTechniques\n"
        "7-1,7,10,train,1,,,4,T1078\n"
        "7-1,7,10,train,,,2,,T1078\n"
        "7-2,7,10,val,,3,,5,\n" + extra,
        encoding="utf-8",
    )
    info = {
        "rows": 3 + extra.count("\n"),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    manifest = {
        "version": "guide_v1",
        "files": {path.name: info},
        "missing_codes": {
            "AccountSid": 441377,
            "IpAddress": 360606,
            "DeviceId": 98799,
            "DeviceName": 153085,
        },
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return path


def test_alert_coverage(tmp_path: Path) -> None:
    path = sample(tmp_path)
    report = inspect_evidence(tmp_path)
    assert report["alerts"] == 2
    assert report["multi_incident_alerts"] == 1
    assert report["device_name_without_id"] == 1
    assert report["coverage_pct"]["DeviceId"] == 50
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        inspect_evidence(tmp_path)


@pytest.mark.parametrize(
    "row", ["7-1,7,10,test,,,,,", "7-1,8,10,train,,,,,", "7-1,7,10,train,,,98799,,"]
)
def test_reject_invalid_evidence(tmp_path: Path, row: str) -> None:
    sample(tmp_path, row + "\n")
    with pytest.raises(ValueError, match="record 4"):
        inspect_evidence(tmp_path)
