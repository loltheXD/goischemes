#!/usr/bin/env python3
"""Build the AP policies/orders index from the official AP GOIR portal.

This is deliberately separate from the myScheme catalogue:
- myScheme = scheme details
- GOIR = AP government orders, policies, guidelines and sanctions

The first full backfill can be large. After that, run with
`--since-year $(date +%Y)` to refresh only the current year and merge with
the existing dataset.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

# GitHub Actions runners sometimes resolve/stall on IPv6 for this host, and
# local resolvers can return SERVFAIL while public DNS is healthy.
_orig_getaddrinfo = socket.getaddrinfo
_DOH_CACHE: dict[str, tuple[str, float]] = {}


def _doh_resolve(host: str) -> str | None:
    try:
        response = requests.get(
            "https://dns.google/resolve",
            params={"name": host, "type": "A"},
            timeout=5,
        )
        for answer in response.json().get("Answer", []):
            if answer.get("type") == 1 and answer.get("data"):
                return str(answer["data"])
    except Exception:  # noqa: BLE001
        return None
    return None


def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    try:
        return _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)
    except socket.gaierror:
        if host != "goir.ap.gov.in":
            raise
        cached = _DOH_CACHE.get(host)
        ip = cached[0] if cached and cached[1] > time.time() else None
        if not ip:
            ip = _doh_resolve(host)
            if not ip:
                raise
            _DOH_CACHE[host] = (ip, time.time() + 1800)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, int(port or 443)))]


socket.getaddrinfo = _ipv4_getaddrinfo

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = SITE / "data"
GOIR_URL = os.environ.get("GOIR_URL") or "https://goir.ap.gov.in/reports.aspx"
_ERRORS: list[str] = []
_ERRORS_LOCK = threading.Lock()

TERMS = [
    "policy",
    "scheme",
    "subsidy",
    "yojana",
    "programme",
    "incentive",
    "financial assistance",
    "guidelines",
    "beneficiary",
    "poultry",
    "gobardhan",
]

# Titles matching these are usually individual service matters, not policies.
EXCLUDE = [
    "transfer", "posting", "appointment", "additional charge", "medical reimbursement",
    "medical expenses", "disciplinary", "vigilance", "tender", "auction", "recruitment",
    "result", "seniority", "probation", "gpf", "general provident fund", "confidential",
    "preventive detention", "name change", "private advertisement", "land allotment",
    "allotment of land", "m/s", "pvt ltd", "private limited", "refund", "marriage advance",
    "acres", "lease", "works executed", "civil works", "government guarantee",
    "ias", "ltc", "leave travel", "tours", "commissioner", "service matters",
    "establishment", "pay revision", "dearness", "public services", "to sri", "to smt",
    "essentiality certificate", "foreign visit", "study tour", "inspection committee",
    "verification of incentive claims", "work executed", "reconstitution",
    "monitoring committee", "home guards", "road safety programme works",
    "badminton", "sports",
]
# At least one of these must appear in the title for the index.
INCLUDE = [
    "policy", "scheme", "subsidy", "yojana", "programme", "incentive",
    "financial assistance", "guidelines", "mission", "beneficiary", "loan",
    "credit", "grant", "pension", "welfare", "poultry", "gobardhan",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
    "Accept-Language": "en-IN,en;q=0.9",
}
if os.environ.get("GOIR_PROXY_TOKEN"):
    HEADERS["X-Proxy-Token"] = os.environ["GOIR_PROXY_TOKEN"]
LOG = logging.getLogger("build-policies")


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\xa0", " ")).strip()


def _hidden(soup: BeautifulSoup) -> dict[str, str]:
    out = {}
    for field in soup.select("input[type=hidden]"):
        if field.get("name"):
            out[field["name"]] = field.get("value", "")
    return out


def _date(value: str) -> str:
    value = _clean(value)
    for fmt in ("%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _parse_rows(soup: BeautifulSoup) -> list[dict[str, Any]]:
    table = soup.select_one("#FileMoveList2")
    if not table:
        return []
    out = []
    for tr in table.select("tr"):
        cells = tr.select("td")
        if len(cells) < 9:
            continue
        go_no = _clean(cells[1].get_text(" ", strip=True))
        go_date = _date(cells[2].get_text(" ", strip=True))
        category = _clean(cells[3].get_text(" ", strip=True))
        title = _clean(cells[4].get_text(" ", strip=True))
        department = _clean(cells[5].get_text(" ", strip=True))
        section = _clean(cells[6].get_text(" ", strip=True))
        amount = _clean(cells[7].get_text(" ", strip=True))
        link = cells[8].select_one("a")
        gid = ""
        if link:
            text = f"{link.get('onclick', '')} {link.get('href', '')}"
            match = re.search(r'downloadFile\("(\d+)"', text)
            if match:
                gid = match.group(1)
        if not title:
            continue
        out.append(
            {
                "id": f"goir:{gid}" if gid else f"goir:{go_no}:{go_date}",
                "goNo": go_no,
                "date": go_date,
                "category": category,
                "title": title,
                "department": department,
                "section": section,
                "amount": amount,
                "url": f"https://goir.ap.gov.in/dgo.ashx?gid={gid}&fileType=E" if gid else GOIR_URL,
                "source": "AP GOIR",
            }
        )
    return out


def _next_page(soup: BeautifulSoup, current: int) -> tuple[int, str] | None:
    candidates: list[tuple[int, str]] = []
    for link in soup.select('a[href*="Repeater1"][href*="lnkPage"]'):
        text = _clean(link.get_text(" ", strip=True))
        if not text.isdigit():
            continue
        number = int(text)
        match = re.search(r"__doPostBack\('([^']+)'", link.get("href", ""))
        if number > current and match:
            candidates.append((number, match.group(1)))
    return min(candidates, key=lambda x: x[0]) if candidates else None


def fetch_term(session: requests.Session, term: str, year: int, days: int = 0) -> list[dict[str, Any]]:
    if days:
        end_dt = date.today()
        start_dt = end_dt - timedelta(days=days)
        start = start_dt.strftime("%d-%m-%Y")
        end = end_dt.strftime("%d-%m-%Y")
    else:
        start = f"01-01-{year}"
        end = f"31-12-{year}" if year < date.today().year else date.today().strftime("%d-%m-%Y")
    response = session.get(GOIR_URL, timeout=(15, 90))
    soup = BeautifulSoup(response.text, "lxml")
    search = {
        "ctl00$ContentPlaceHolder1$DDLDeptname": "-1",
        "ctl00$ContentPlaceHolder1$sectddl": "-1",
        "ctl00$ContentPlaceHolder1$txtGoNo": "",
        "ctl00$ContentPlaceHolder1$DDLGoType": "-1",
        "ctl00$ContentPlaceHolder1$DdlGo_cat": "-1",
        "ctl00$ContentPlaceHolder1$txtfrmdate": start,
        "ctl00$ContentPlaceHolder1$txttodate": end,
        "ctl00$ContentPlaceHolder1$fAmount": "",
        "ctl00$ContentPlaceHolder1$tAmount": "",
        "ctl00$ContentPlaceHolder1$txtSearchText": term,
    }
    data = {**_hidden(soup), **search, "ctl00$ContentPlaceHolder1$BtnSearch": "Search"}
    response = session.post(GOIR_URL, data=data, timeout=(15, 90))
    soup = BeautifulSoup(response.text, "lxml")
    results = _parse_rows(soup)
    current = 1
    for _ in range(200):
        nxt = _next_page(soup, current)
        if not nxt:
            break
        current, target = nxt
        data = {**_hidden(soup), **search, "__EVENTTARGET": target, "__EVENTARGUMENT": ""}
        response = session.post(GOIR_URL, data=data, timeout=(15, 90))
        soup = BeautifulSoup(response.text, "lxml")
        results.extend(_parse_rows(soup))
    return results


def fetch_term_retry(term: str, year: int, days: int) -> list[dict[str, Any]] | None:
    session = requests.Session()
    session.headers.update(HEADERS)
    for attempt in range(2):
        try:
            return fetch_term(session, term, year, days)
        except Exception as exc:  # noqa: BLE001
            LOG.warning("  %s/%s attempt %d failed: %s", year, term, attempt + 1, exc)
            if attempt == 1:
                with _ERRORS_LOCK:
                    _ERRORS.append(f"{term}: {type(exc).__name__}: {str(exc)[:220]}")
            time.sleep(2 + attempt * 3)
    return None


def _write_status(terms_hit: int, new_records: int, total: int) -> None:
    payload = {
        "lastAttempt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "ok" if terms_hit else "failed",
        "searchesSucceeded": terms_hit,
        "searchesTotal": len(TERMS),
        "newRecords": new_records,
        "total": total,
        "errors": _ERRORS[:6],
    }
    (DATA / "ap-status.json").write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )


def _has(text: str, term: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text))


def relevant(item: dict[str, Any]) -> bool:
    title = item["title"].lower()
    if any(_has(title, word) for word in EXCLUDE):
        return False
    return any(_has(title, word) for word in INCLUDE)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--since-year", type=int, default=2008)
    parser.add_argument("--until-year", type=int, default=date.today().year)
    parser.add_argument("--recent-days", type=int, default=0,
                        help="Scan only the last N days (for daily refreshes) instead of the full year")
    parser.add_argument("--workers", type=int, default=2,
                        help="Number of parallel GOIR term searches")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    DATA.mkdir(parents=True, exist_ok=True)
    existing_path = DATA / "policies.json"
    existing: dict[str, dict[str, Any]] = {}
    if existing_path.exists():
        try:
            payload = json.loads(existing_path.read_text(encoding="utf-8"))
            existing = {x["id"]: x for x in payload.get("policies", [])}
            LOG.info("Loaded %d existing policy records", len(existing))
        except Exception as exc:  # noqa: BLE001
            LOG.warning("Could not load existing policies: %s", exc)

    found: dict[str, dict[str, Any]] = dict(existing)
    terms_hit = 0

    for year in ([date.today().year] if args.recent_days else range(args.since_year, args.until_year + 1)):
        LOG.info("Year %d (workers=%d)", year, args.workers)
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = {
                pool.submit(fetch_term_retry, term, year, args.recent_days): term
                for term in TERMS
            }
            for future in as_completed(futures):
                term = futures[future]
                rows = future.result()
                if rows is None:
                    continue
                added = 0
                for row in rows:
                    if not relevant(row):
                        continue
                    if row["id"] not in found:
                        found[row["id"]] = row
                        added += 1
                terms_hit += 1
                LOG.info("  %-22s %3d rows, %3d new", term, len(rows), added)

    new_records = len(found) - len(existing)
    if terms_hit == 0:
        _write_status(terms_hit, 0, len(found))
        LOG.error("All searches failed; leaving existing policy data unchanged")
        return 1

    _write_status(terms_hit, new_records, len(found))
    policies = sorted(found.values(), key=lambda x: (x.get("date", ""), x.get("id", "")), reverse=True)
    payload = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "AP Government Orders Issue Register (GOIR)",
        "total": len(policies),
        "policies": policies,
    }
    existing_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    latest = {
        "generatedAt": payload["generatedAt"],
        "source": payload["source"],
        "total": payload["total"],
        "policies": policies[:12],
    }
    (DATA / "policies-latest.json").write_text(
        json.dumps(latest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    LOG.info("Wrote %d policy records after %d searches", len(policies), terms_hit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
