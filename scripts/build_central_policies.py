#!/usr/bin/env python3
"""Build the central government policies/orders index from eGazette of India.

The eGazette text search only returns records that match a small set of
keywords, which undercounts the real index. This builder walks the official
publish-date listing month by month, keeps Central Government gazettes whose
subject looks like a policy/scheme/subsidy/guideline order, and merges them
with the existing dataset.

eGazette exposes a gazette ID (and therefore a stable PDF link) from 2020
onward; for 2014–2019 the listing shows a numeric PDF ID in the form
"NOT available ( 196288 )"; we extract that number and link directly to
WriteReadData/{year}/{id}.pdf.

First backfill:
    python scripts/build_central_policies.py --from 2014-01 --to 2026-12

Daily/current refresh (current month plus the previous month):
    python scripts/build_central_policies.py --months-back 2
"""
from __future__ import annotations

import argparse
import calendar
import json
import logging
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

requests.packages.urllib3.disable_warnings()

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"
BASE = "https://egazette.gov.in/"
OUT = DATA / "central-policies.json"
LATEST = DATA / "central-policies-latest.json"

# Subject terms that indicate a policy, scheme, subsidy, guideline or
# welfare order rather than a routine appointment/land/tax notice.
INCLUDE = [
    "scheme", "yojana", "subsidy", "incentive", "financial assistance",
    "guideline", "mission", "programme", "program", "welfare", "beneficiary",
    "pension", "insurance", "scholarship", "fellowship", "loan", "credit",
    "grant", "fund", "policy", "startup", "msme", "skill", "employment",
    "housing", "health", "education", "agriculture", "farmer", "women",
    "child", "tribal", "disability", "food", "nutrition", "sanitation",
    "water", "electricity", "solar", "tourism", "sports", "labour", "worker",
    "artisan", "weaver", "fisher", "tenant",
    "highway", "expressway", "greenfield", "railway", "airport", "port",
    "metro", "bridge", "corridor", "bypass", "flyover",
    "road infrastructure", "roadmap", "six-lining", "six-laning",
]

EXCLUDE = [
    "recruitment", "appointment", "appoints", "appointed", "posting",
    "transfer of", "seniority", "probation", "deputation", "promotion",
    "cadre", "disciplinary", "vigilance", "tender", "auction", "result",
    "examination", "admission", "indian standards", "standardisation",
    "standardization", "recruitment rules", "conditions of service",
    "pay revision", "dearness allowance", "provident fund",
    "medical reimbursement", "medical expenses", "leave travel", "court",
    "tribunal", "arbitration", "land acquisition", "name change",
    "private advertisement", "income tax", "customs", "excise", "tariff",
    "import policy", "export policy", "foreign trade policy",
    "transmission scheme", "transmission system", "transmission line",
    "competitive bidding", "stock exchange", "securities",
    "banking regulation", "insurance regulatory",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": BASE,
}
LOG = logging.getLogger("build-central-policies")


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\xa0", " ")).strip()


def _hidden(soup: BeautifulSoup) -> dict[str, str]:
    return {
        field["name"]: field.get("value", "")
        for field in soup.select("input[type=hidden][name]")
    }


def _controls(soup: BeautifulSoup) -> dict[str, str]:
    out: dict[str, str] = {}
    for el in soup.select("input[name],select[name]"):
        name = el.get("name")
        if not name or name.startswith("__"):
            continue
        if el.get("type") in ("submit", "image", "button", "reset"):
            continue
        if el.name == "select":
            option = el.select_one("option[selected]") or el.select_one("option")
            out[name] = option.get("value", "") if option else ""
        elif el.get("type") in ("radio", "checkbox"):
            if el.has_attr("checked"):
                out[name] = el.get("value", "on")
        else:
            out[name] = el.get("value", "")
    return out


def _span(cell: BeautifulSoup, suffix: str) -> str:
    node = cell.select_one(f'[id*="lbl_{suffix}"]')
    return _clean(node.get_text(" ", strip=True)) if node else ""


def _date(value: str) -> str:
    value = _clean(value)
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _pdf_url(gid: str, iso_date: str) -> str:
    match = re.search(r"(\d+)$", gid)
    if not match or not iso_date:
        return BASE
    return f"{BASE}WriteReadData/{iso_date[:4]}/{match.group(1)}.pdf"


STATES = [
    "andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh",
    "goa", "gujarat", "haryana", "himachal pradesh", "jharkhand", "karnataka",
    "kerala", "madhya pradesh", "maharashtra", "manipur", "meghalaya",
    "mizoram", "nagaland", "odisha", "punjab", "rajasthan", "sikkim",
    "tamil nadu", "telangana", "tripura", "uttar pradesh", "uttarakhand",
    "west bengal", "delhi", "jammu", "kashmir", "ladakh", "puducherry",
    "chandigarh", "andaman", "dadra", "daman", "lakshadweep",
]


def _is_central(ministry: str) -> bool:
    value = ministry.lower()
    if "government of india" in value:
        return True
    if value.startswith(("government of", "govt", "state of")):
        return not any(state in value for state in STATES)
    return True


def _parse_rows(soup: BeautifulSoup) -> list[dict[str, Any]]:
    table = soup.find("table", id="gvGazetteList")
    if not table:
        return []
    records: list[dict[str, Any]] = []
    for tr in table.find_all("tr"):
        cells = tr.find_all("td")
        if len(cells) < 9:
            continue
        serial = _clean(cells[0].get_text(" ", strip=True)).rstrip(".")
        base = 1 if serial.isdigit() else 0
        if len(cells) < base + 9:
            continue
        raw_gid = _span(cells[base + 8], "UGID") or _clean(cells[base + 8].get_text(" ", strip=True))
        subject = _span(cells[base + 3], "Subject")
        if not raw_gid or not subject:
            continue
        ministry = _span(cells[base], "Ministry")
        if raw_gid.startswith("CG-"):
            gid = raw_gid
            go_no = raw_gid
        elif raw_gid.startswith("SG-"):
            continue
        else:
            match = re.search(r"\(\s*(\d+)\s*\)", raw_gid)
            if not match or not _is_central(ministry):
                continue
            go_no = match.group(1)
            gid = f"EG-{go_no}"
        published = _span(cells[base + 7], "PublishDate")
        iso = _date(published)
        department = _span(cells[base + 1], "Department")
        office = _span(cells[base + 2], "Office")
        dept = ministry
        if department and department.lower() not in ("not applicable", "na", "n/a"):
            dept = f"{ministry} — {department}"
        records.append(
            {
                "id": f"egazette:{gid}",
                "goNo": go_no,
                "date": iso,
                "category": _span(cells[base + 4], "Category"),
                "title": subject,
                "department": dept,
                "ministry": ministry,
                "office": office if office.lower() not in ("not applicable", "na", "n/a") else "",
                "section": _span(cells[base + 5], "PartSection"),
                "govt": "central",
                "source": "eGazette of India",
                "url": _pdf_url(gid, iso),
            }
        )
    return records


def _has(text: str, term: str) -> bool:
    escaped = re.escape(term)
    if term.endswith("y"):
        forms = rf"(?:{escaped}|{re.escape(term[:-1])}ies)"
    elif term.endswith(("s", "x", "z", "ch", "sh")):
        forms = rf"{escaped}(?:es)?"
    else:
        forms = rf"{escaped}(?:s)?"
    return bool(re.search(rf"(?<![a-z0-9]){forms}(?![a-z0-9])", text))


def relevant(item: dict[str, Any]) -> bool:
    title = item["title"].lower()
    if any(_has(title, word) for word in EXCLUDE):
        return False
    if re.search(r"\bnh[-\s]?\d+[a-z]*\b", title):
        return True
    return any(_has(title, word) for word in INCLUDE)


def _load_existing() -> dict[str, dict[str, Any]]:
    if not OUT.exists():
        return {}
    try:
        payload = json.loads(OUT.read_text(encoding="utf-8"))
        return {item["id"]: item for item in payload.get("policies", [])}
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        LOG.warning("Could not load existing central policies: %s", exc)
        return {}


def _write(policies: list[dict[str, Any]]) -> None:
    policies = sorted(policies, key=lambda item: (item.get("date", ""), item.get("id", "")), reverse=True)
    payload = {
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total": len(policies),
        "source": "eGazette of India",
        "sourceUrl": BASE,
        "coverage": "2014 onwards",
        "policies": policies,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(OUT)
    latest = {
        "generatedAt": payload["generatedAt"],
        "total": len(policies),
        "policies": policies[:12],
    }
    temp = LATEST.with_suffix(".tmp")
    temp.write_text(json.dumps(latest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(LATEST)
    LOG.info("Wrote %d central policies/orders to %s", len(policies), OUT)


class GazetteClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.verify = False
        self.session.headers.update(HEADERS)

    def _start_publish_search(self) -> str:
        response = self.session.get(BASE, timeout=45)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "lxml")
        data = _hidden(soup)
        data["__EVENTTARGET"] = "sgzt"
        data["__EVENTARGUMENT"] = ""
        response = self.session.post(BASE, data=data, timeout=45)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "lxml")
        data = _hidden(soup)
        data["btnPublish"] = "Search by Publish Date"
        response = self.session.post(urljoin(BASE, "SearchMenu.aspx"), data=data, timeout=45)
        response.raise_for_status()
        return response.url

    def month(self, year: int, month: int) -> list[dict[str, Any]]:
        today = date.today()
        last_day = calendar.monthrange(year, month)[1]
        if (year, month) > (today.year, today.month):
            return []
        if (year, month) == (today.year, today.month):
            last_day = today.day
        start = f"01-{calendar.month_abbr[month]}-{year}"
        end = f"{last_day}-{calendar.month_abbr[month]}-{year}"
        url = self._start_publish_search()
        response = self.session.get(url, timeout=45)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "lxml")
        data = _hidden(soup)
        data.update(_controls(soup))
        data.update(
            {
                "txtDateFrom": start,
                "txtDateTo": end,
                "ImgSubmit.x": "50",
                "ImgSubmit.y": "15",
            }
        )
        response = self.session.post(url, data=data, timeout=180)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "lxml")
        records = _parse_rows(soup)
        page = 1
        while page < 120:
            numbers = []
            for link in soup.select('#gvGazetteList a[href*="Page$"]'):
                match = re.search(r"Page\$(\d+)", link.get("href", ""))
                if match:
                    numbers.append(int(match.group(1)))
            upcoming = [number for number in numbers if number > page]
            if not upcoming:
                break
            next_page = min(upcoming)
            data = _hidden(soup)
            data.update(_controls(soup))
            data["__EVENTTARGET"] = "gvGazetteList"
            data["__EVENTARGUMENT"] = f"Page${next_page}"
            response = self.session.post(url, data=data, timeout=180)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "lxml")
            records.extend(_parse_rows(soup))
            page = next_page
        return records


def _months(start: str, end: str) -> list[tuple[int, int]]:
    start_year, start_month = map(int, start.split("-"))
    end_year, end_month = map(int, end.split("-"))
    months = []
    year, month = start_year, start_month
    while (year, month) <= (end_year, end_month):
        months.append((year, month))
        month += 1
        if month > 12:
            month = 1
            year += 1
    return months


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="start", default=f"{date.today().year}-01")
    parser.add_argument("--to", dest="end", default=f"{date.today().year}-{date.today().month:02d}")
    parser.add_argument("--months-back", type=int, default=0)
    parser.add_argument("--clean-only", action="store_true")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO), format="%(message)s")

    existing = _load_existing()
    LOG.info("Loaded %d existing central records", len(existing))
    if args.clean_only:
        _write([item for item in existing.values() if relevant(item)])
        return 0

    if args.months_back:
        today = date.today()
        end_year, end_month = today.year, today.month
        start_year, start_month = end_year, end_month
        for _ in range(max(1, args.months_back) - 1):
            start_month -= 1
            if start_month < 1:
                start_month = 12
                start_year -= 1
        args.start = f"{start_year}-{start_month:02d}"
        args.end = f"{end_year}-{end_month:02d}"

    found: dict[str, dict[str, Any]] = dict(existing)
    client = GazetteClient()
    months = _months(args.start, args.end)
    total_months = len(months)
    for index, (year, month) in enumerate(months, start=1):
        for attempt in range(3):
            try:
                records = client.month(year, month)
                break
            except (requests.RequestException, ValueError) as exc:
                LOG.warning("  retry %s-%02d (%s)", year, month, exc)
                time.sleep(3 + attempt * 5)
                client = GazetteClient()
        else:
            LOG.error("  failed %s-%02d", year, month)
            continue
        added = 0
        for record in records:
            if not relevant(record):
                continue
            if record["id"] not in found:
                added += 1
            found[record["id"]] = record
        _write(list(found.values()))
        LOG.info(
            "[%d/%d] %s-%02d: %d central gazettes, %d new (%d total)",
            index, total_months, year, month, len(records), added, len(found),
        )
        time.sleep(0.5)

    _write(list(found.values()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
