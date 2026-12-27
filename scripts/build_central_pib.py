#!/usr/bin/env python3
"""Build a central policy/announcement index from PIB press releases.

eGazette only carries gazetted notifications. PIB publishes the scheme
launches, cabinet approvals and infrastructure announcements (highways,
expressways, rail, ports, airports) that never appear in the gazette.
This builder walks PIB's date-filtered release listing and keeps titles
that look like schemes, policies, subsidies, guidelines, welfare measures
or major infrastructure projects.

Full backfill:
    python scripts/build_central_pib.py --from 2017-01-01 --to 2026-12-31

Daily refresh:
    python scripts/build_central_pib.py --days-back 2
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

requests.packages.urllib3.disable_warnings()

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"
BASE = "https://www.pib.gov.in/allRel.aspx?reg=3&lang=1"
BASE_TEMPLATE = "https://www.pib.gov.in/allRel.aspx?reg={reg}&lang=1"
DEFAULT_REGIONS = [3, 45, 5]  # PIB Delhi, PIB Vijayawada, PIB Hyderabad
DETAIL = "https://www.pib.gov.in/PressReleaseDetail.aspx?PRID="
OUT = DATA / "central-pib.json"

# Strong policy/scheme terms. A PIB release must contain one of these in its
# title to enter the index.
INCLUDE = [
    "scheme", "yojana", "subsidy", "incentive", "financial assistance",
    "guideline", "mission", "beneficiary", "scholarship", "fellowship",
    "pension", "insurance", "loan", "credit", "grant", "fund", "policy",
    "programme", "cabinet approves", "cabinet decision", "union cabinet",
    "cabinet committee", "ccea", "bill", "ordinance",
    "greenfield", "expressway", "highway", "corridor", "bypass", "flyover",
    "metro", "railway", "airport", "port", "bridge", "dedicated freight",
    "vande bharat", "industrial corridor", "inaugurates", "inaugurated",
    "road infrastructure", "roadmap", "roads", "road project",
    "six-lining", "six-laning",
]

EXCLUDE = [
    "recruitment", "appointment", "posting", "transfer", "seniority",
    "probation", "deputation", "promotion", "disciplinary", "vigilance",
    "tender", "auction", "result", "examination", "admission", "court",
    "tribunal", "land acquisition", "condolence", "obituary", "greets",
    "birth anniversary", "tribute", "wishes", "congratulates",
    "parliament question", "starred question", "unstarred question",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": BASE,
}
LOG = logging.getLogger("build-central-pib")


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\xa0", " ")).strip()


def _hidden(soup: BeautifulSoup) -> dict[str, str]:
    return {
        field["name"]: field.get("value", "")
        for field in soup.select("input[type=hidden][name]")
    }


def _has(text: str, term: str) -> bool:
    escaped = re.escape(term)
    if term.endswith("y"):
        forms = rf"(?:{escaped}|{re.escape(term[:-1])}ies)"
    elif term.endswith(("s", "x", "z", "ch", "sh")):
        forms = rf"{escaped}(?:es)?"
    else:
        forms = rf"{escaped}(?:s)?"
    return bool(re.search(rf"(?<![a-z0-9]){forms}(?![a-z0-9])", text))


def relevant(title: str) -> bool:
    value = title.lower()
    if any(_has(value, word) for word in EXCLUDE):
        return False
    if re.search(r"\bnh[-\s]?\d+[a-z]*\b", value):
        return True
    return any(_has(value, word) for word in INCLUDE)


def _parse_links(soup: BeautifulSoup, day: date) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for link in soup.find_all("a", href=True):
        href = link["href"]
        if "PRID=" not in href:
            continue
        title = _clean(link.get_text(" ", strip=True))
        if not title or not relevant(title):
            continue
        match = re.search(r"PRID=(\d+)", href)
        if not match:
            continue
        prid = match.group(1)
        records.append(
            {
                "id": f"pib:{prid}",
                "goNo": f"PIB-{prid}",
                "date": day.isoformat(),
                "category": "Press release",
                "title": title,
                "department": "Press Information Bureau",
                "ministry": "Government of India",
                "section": "",
                "govt": "central",
                "source": "PIB",
                "url": f"{DETAIL}{prid}",
            }
        )
    return records


class PibClient:
    def __init__(self, regions: list[int] | None = None) -> None:
        self.session = requests.Session()
        self.session.verify = False
        self.session.headers.update(HEADERS)
        self.regions = regions or DEFAULT_REGIONS

    def day(self, day: date) -> list[dict[str, Any]]:
        records: dict[str, dict[str, Any]] = {}
        succeeded = 0
        last_error: Exception | None = None
        for reg in self.regions:
            base = BASE_TEMPLATE.format(reg=reg)
            try:
                response = self.session.get(base, timeout=45)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "lxml")
                data = _hidden(soup)
                data.update(
                    {
                        "ctl00$Bar1$ddlregion": str(reg),
                        "ctl00$Bar1$ddlLang": "1",
                        "ctl00$ContentPlaceHolder1$ddlday": str(day.day),
                        "ctl00$ContentPlaceHolder1$ddlMonth": str(day.month),
                        "ctl00$ContentPlaceHolder1$ddlYear": str(day.year),
                        "ctl00$ContentPlaceHolder1$ddlMinistry": "0",
                        "__EVENTTARGET": "ctl00$ContentPlaceHolder1$ddlday",
                        "__EVENTARGUMENT": "",
                    }
                )
                response = self.session.post(base, data=data, timeout=90)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "lxml")
                for record in _parse_links(soup, day):
                    records[record["id"]] = record
                succeeded += 1
            except requests.RequestException as exc:
                LOG.warning("  PIB region %s failed for %s: %s", reg, day, exc)
                last_error = exc
        if succeeded == 0 and last_error is not None:
            raise last_error
        return list(records.values())


def _load_existing(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return {item["id"]: item for item in payload.get("policies", [])}
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        LOG.warning("Could not load %s: %s", path, exc)
        return {}


def _write(records: dict[str, dict[str, Any]], path: Path) -> None:
    policies = sorted(records.values(), key=lambda item: (item.get("date", ""), item.get("id", "")), reverse=True)
    payload = {
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total": len(policies),
        "source": "PIB",
        "policies": policies,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(path)
    LOG.info("Wrote %d PIB records to %s", len(policies), path)


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="start", default="2017-01-01")
    parser.add_argument("--to", dest="end", default=date.today().isoformat())
    parser.add_argument("--days-back", type=int, default=0)
    parser.add_argument("--regions", default="3,45,5",
                        help="Comma-separated PIB region IDs (3 Delhi, 45 Vijayawada, 5 Hyderabad)")
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO), format="%(message)s")
    regions = [int(value) for value in args.regions.split(",") if value.strip()] or DEFAULT_REGIONS

    if args.days_back:
        end = date.today()
        start = end - timedelta(days=max(1, args.days_back) - 1)
    else:
        start = _parse_date(args.start)
        end = _parse_date(args.end)
    path = Path(args.out)
    existing = _load_existing(path)
    LOG.info("Loaded %d existing PIB records; regions=%s", len(existing), regions)

    client = PibClient(regions)
    found = dict(existing)
    day = start
    count = 0
    while day <= end:
        for attempt in range(3):
            try:
                records = client.day(day)
                break
            except requests.RequestException as exc:
                LOG.warning("retry %s (%s)", day, exc)
                time.sleep(2 + attempt * 4)
                client = PibClient(regions)
        else:
            LOG.error("failed %s", day)
            day += timedelta(days=1)
            continue
        added = 0
        for record in records:
            if record["id"] not in found:
                added += 1
            found[record["id"]] = record
        count += 1
        if count % 10 == 0 or day == end:
            _write(found, path)
        if added:
            LOG.info("%s: %d new (%d total)", day, added, len(found))
        day += timedelta(days=1)
        time.sleep(0.15)

    _write(found, path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
