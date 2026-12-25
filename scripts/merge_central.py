#!/usr/bin/env python3
"""Merge the eGazette and PIB central datasets into the site's central index."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"
GAZETTE = DATA / "central-policies.json"
PIB = DATA / "central-pib.json"
LATEST = DATA / "central-policies-latest.json"
LOG = logging.getLogger("merge-central")


def _load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload.get("policies", [])
    except (OSError, json.JSONDecodeError) as exc:
        LOG.warning("Could not read %s: %s", path, exc)
        return []


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    gazette = _load(GAZETTE)
    pib = _load(PIB)
    merged: dict[str, dict] = {}
    seen_pib: set[tuple[str, str]] = set()
    for item in gazette + pib:
        if item.get("source") == "PIB":
            key = (item.get("date", ""), re.sub(r"\s+", " ", item.get("title", "").lower()).strip())
            if key in seen_pib:
                continue
            seen_pib.add(key)
        merged[item["id"]] = item
    policies = sorted(merged.values(), key=lambda item: (item.get("date", ""), item.get("id", "")), reverse=True)
    payload = {
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total": len(policies),
        "source": "eGazette of India + PIB",
        "coverage": "2014 onwards",
        "policies": policies,
    }
    temp = GAZETTE.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(GAZETTE)
    latest = {
        "generatedAt": payload["generatedAt"],
        "total": len(policies),
        "policies": policies[:12],
    }
    temp = LATEST.with_suffix(".tmp")
    temp.write_text(json.dumps(latest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(LATEST)
    LOG.info("Merged %d gazette + %d PIB records -> %d central records", len(gazette), len(pib), len(policies))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
