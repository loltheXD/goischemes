#!/usr/bin/env python3
"""Write site/data/site-meta.json with the site version and last run time."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = SITE / "data"


def _version() -> str:
    path = ROOT / "VERSION"
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    return "0.0.0"


def _generated(name: str) -> str:
    path = DATA / name
    if not path.exists():
        return ""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return str(payload.get("generatedAt") or "")
    except (OSError, json.JSONDecodeError):
        return ""


def _commit() -> str:
    sha = os.environ.get("GITHUB_SHA", "").strip()
    if sha:
        return sha[:7]
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short=7", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def main() -> int:
    now = datetime.now(timezone.utc)
    meta = {
        "version": _version(),
        "lastRun": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": _commit(),
        "workflow": os.environ.get("GITHUB_WORKFLOW", "local"),
        "runId": os.environ.get("GITHUB_RUN_ID", ""),
        "catalogGeneratedAt": _generated("catalog.json"),
        "apPoliciesGeneratedAt": _generated("policies.json"),
        "centralPoliciesGeneratedAt": _generated("central-policies.json"),
    }
    path = DATA / "site-meta.json"
    path.write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {path}: v{meta['version']} lastRun={meta['lastRun']} commit={meta['commit']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
