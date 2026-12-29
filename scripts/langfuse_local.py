"""Manage the independent Y7 stack. No agent or SDK dependencies."""

import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import time
from datetime import datetime
from http.client import HTTPConnection
from pathlib import Path

COMPOSE = Path(__file__).resolve().parents[1] / "infrastructure/langfuse/compose.yaml"
CONFIG = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / ".config"))
    / "CyberSOC/langfuse.env"
)


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    values = {
        f"LF_{name}": secrets.token_hex(32)
        for name in (
            "POSTGRES",
            "CLICKHOUSE",
            "REDIS",
            "MINIO",
            "SALT",
            "ENCRYPTION",
            "AUTH",
        )
    }
    values.update(
        LF_EMAIL="admin@cybersoc.local",
        LF_PASSWORD=secrets.token_urlsafe(24) + "aA1!",
        LANGFUSE_BASE_URL="http://localhost:3100",
        LANGFUSE_PUBLIC_KEY="pk-lf-" + secrets.token_hex(16),
        LANGFUSE_SECRET_KEY="sk-lf-" + secrets.token_hex(32),
    )
    with open(
        path, "x", encoding="utf8", opener=lambda p, flags: os.open(p, flags, 0o600)
    ) as f:
        for key, value in values.items():
            print(f"{key}={value}", file=f)


def _request(config, path, body=None):
    pair = config["LANGFUSE_PUBLIC_KEY"] + ":" + config["LANGFUSE_SECRET_KEY"]
    auth = "Basic " + base64.b64encode(pair.encode()).decode()
    conn = HTTPConnection("127.0.0.1", 3100, timeout=5)
    try:
        conn.request(
            "GET" if body is None else "POST",
            "/api/public/" + path,
            body=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": auth, "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status == 404 and body is None and path.startswith("v2/prompts/"):
            return None
        if response.status not in (200, 201):
            raise OSError(f"Langfuse HTTP {response.status}")
        return json.load(response)
    finally:
        conn.close()


def _get(config, path):
    return _request(config, path)["data"]


def sync_prompts(config):
    if not verify(config):
        raise ValueError("Unexpected Langfuse project")
    source = Path(__file__).resolve().parents[1] / "configs/prompts/investigation.json"
    versions = json.loads(source.read_text(encoding="utf8"))
    for number, spec in enumerate(versions, 1):
        path = f"v2/prompts/investigation?version={number}"
        current = _request(config, path)
        if current is None:
            latest = _request(config, "v2/prompts/investigation?label=latest")
            if (latest or {}).get("version", 0) != number - 1:
                raise ValueError("Unexpected prompt history")
            _request(config, "v2/prompts", spec)
            current = _request(config, path)
        if (
            not current
            or current["version"] != number
            or any(current[k] != spec[k] for k in ("name", "type", "prompt", "config"))
            or not set(spec["labels"]).issubset(current["labels"])
        ):
            raise ValueError(
                f"Prompt mismatch at version {number}. Check Langfuse before retrying."
            )
        print(current["name"], number, current["labels"])


def verify(config):
    return any(p["id"] == "cybersoc-y7" for p in _get(config, "projects"))


def metrics(config, trace_id):
    if not re.fullmatch("[0-9a-f]{32}", trace_id):
        raise ValueError("Expected a 32-character hexadecimal trace ID")
    rows = _get(
        config,
        f"v2/observations?traceId={trace_id}&fields=core,basic,usage,model,prompt",
    )
    if not rows:
        raise ValueError("Trace not available yet. Retry in a few seconds.")
    for row in sorted(rows, key=lambda item: item["startTime"]):
        start = datetime.fromisoformat(row["startTime"])
        duration = "n/a"
        if row.get("endTime"):
            elapsed = (datetime.fromisoformat(row["endTime"]) - start).total_seconds()
            duration = f"{elapsed:.3f} s"
        print(row["type"], row["name"], duration, row["level"])
        if row["type"] == "GENERATION":
            if row.get("promptName"):
                print(
                    "  prompt", row["promptName"], "version", row.get("promptVersion")
                )
            usage = row.get("usageDetails") or {}
            print(
                "  tokens",
                " ".join(
                    f"{k}={usage.get(k, 'n/a')}" for k in ("input", "output", "total")
                ),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["up", "stop", "ps", "check", "config", "metrics", "prompts"]
    )
    parser.add_argument("--trace-id")
    args = parser.parse_args()
    action = args.action
    if action == "up":
        initialize(CONFIG)
    if not CONFIG.exists():
        raise SystemExit("Configuration missing. Run the up command first.")
    values = dict(
        line.split("=", 1)
        for line in CONFIG.read_text(encoding="utf8").splitlines()
        if line
    )
    if action == "prompts":
        return sync_prompts(values)
    if action == "metrics":
        try:
            return metrics(values, args.trace_id or "")
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
    if action != "check":
        cmd = [
            "docker",
            "compose",
            "-p",
            "cybersoc-langfuse",
            "--env-file",
            str(CONFIG),
            "-f",
            str(COMPOSE),
            action,
        ]
        if action == "up":
            cmd.append("-d")
        if action == "config":
            cmd.append("--quiet")
        subprocess.run(cmd, check=True, env={**os.environ, **values})
    if action in ("check", "up"):
        deadline = time.monotonic() + (180 if action == "up" else 5)
        while True:
            try:
                if verify(values):
                    print("CyberSOC Y7 OK - http://localhost:3100")
                    return
            except (OSError, ValueError, KeyError):
                pass
            if time.monotonic() > deadline:
                raise SystemExit(
                    "Project unavailable. Check service status and retry check."
                )
            time.sleep(3)


if __name__ == "__main__":
    main()
