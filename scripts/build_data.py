#!/usr/bin/env python3
"""Build the static AP Scheme Hub data from the official myScheme API.

Usage:
    python scripts/build_data.py
    python scripts/build_data.py --limit 20   # quick test
"""
from __future__ import annotations

import argparse
import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = SITE / "data"
SCHEMES = DATA / "schemes"

SEARCH_URL = "https://www.myscheme.gov.in/api/apisetu/search/schemes"
DETAIL_URL = "https://www.myscheme.gov.in/api/apisetu/schemes"
DOCS_URL = "https://www.myscheme.gov.in/api/apisetu/schemes/{scheme_id}/documents"
FAQS_URL = "https://www.myscheme.gov.in/api/apisetu/schemes/{scheme_id}/faqs"
PUBLIC_SCHEME_URL = "https://www.myscheme.gov.in/schemes/{slug}"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
    "Referer": "https://www.myscheme.gov.in/search",
}

AP_QUERY = [{"identifier": "beneficiaryState", "value": "Andhra Pradesh"}]
CENTRAL_QUERY = [{"identifier": "level", "value": "Central"}]


def get_json(session: requests.Session, url: str, params: dict[str, Any] | None = None) -> Any:
    last: Exception | None = None
    for attempt in range(3):
        try:
            response = session.get(url, params=params, headers=HEADERS, timeout=45)
            response.raise_for_status()
            return response.json()
        except Exception as exc:  # noqa: BLE001 - retry any transport/JSON error
            last = exc
            time.sleep(0.8 * (attempt + 1))
    raise last  # type: ignore[misc]


def search_schemes(session: requests.Session, query: list[dict[str, str]]) -> list[dict[str, Any]]:
    offset = 0
    size = 100
    items: list[dict[str, Any]] = []
    while True:
        payload = get_json(
            session,
            SEARCH_URL,
            {
                "lang": "en",
                "q": json.dumps(query, separators=(",", ":")),
                "keyword": "",
                "sort": "",
                "from": offset,
                "size": size,
            },
        )
        data = payload.get("data", {})
        hits = data.get("hits", {})
        page = hits.get("page", {})
        batch = hits.get("items", [])
        items.extend(batch)
        total = int(page.get("total", 0) or 0)
        offset += size
        if not batch or offset >= total:
            break
    return items


def inline(nodes: list[dict[str, Any]] | None) -> str:
    if not nodes:
        return ""
    out: list[str] = []
    for node in nodes:
        if not isinstance(node, dict):
            out.append(html.escape(str(node)))
            continue
        if node.get("type") == "link":
            href = str(node.get("url") or "#")
            if not re.match(r"^https?://", href):
                href = "#"
            out.append(
                f'<a href="{html.escape(href, quote=True)}" target="_blank" rel="noopener">'
                f"{inline(node.get('children'))}</a>"
            )
            continue
        text = html.escape(str(node.get("text", "")))
        if node.get("bold") and text:
            text = f"<strong>{text}</strong>"
        if node.get("italic") and text:
            text = f"<em>{text}</em>"
        out.append(text)
    return "".join(out)


def blocks(nodes: list[dict[str, Any]] | None) -> str:
    if not nodes:
        return ""
    out: list[str] = []
    for node in nodes:
        if not isinstance(node, dict):
            out.append(f"<p>{html.escape(str(node))}</p>")
            continue
        kind = node.get("type")
        children = node.get("children")
        if kind == "paragraph":
            out.append(f"<p>{inline(children)}</p>")
        elif kind == "heading_four":
            out.append(f"<h4>{inline(children)}</h4>")
        elif kind == "heading_three":
            out.append(f"<h3>{inline(children)}</h3>")
        elif kind in {"ol_list", "ul_list"}:
            tag = "ol" if kind == "ol_list" else "ul"
            inner: list[str] = []
            for child in children or []:
                if isinstance(child, dict) and child.get("type") == "list_item":
                    inner.append(f"<li>{blocks(child.get('children'))}</li>")
                else:
                    inner.append(f"<li>{inline([child])}</li>")
            out.append(f"<{tag}>{''.join(inner)}</{tag}>")
        elif kind == "list_item":
            out.append(f"<li>{blocks(children)}</li>")
        elif kind == "line_break":
            out.append("<br>")
        elif kind == "text":
            out.append(f"<p>{inline([node])}</p>")
        else:
            if children:
                out.append(blocks(children))
            elif node.get("text"):
                out.append(f"<p>{html.escape(str(node['text']))}</p>")
    return "".join(out)


def md_fallback(value: str | None) -> str:
    if not value:
        return ""
    # Small, dependency-free fallback for official Markdown snippets.
    value = html.escape(value).replace("&lt;br&gt;", "<br>")
    value = re.sub(r"^#### (.+)$", r"<h4>\1</h4>", value, flags=re.M)
    value = re.sub(r"^### (.+)$", r"<h3>\1</h3>", value, flags=re.M)
    value = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", value)
    lines = []
    in_list = False
    for line in value.splitlines():
        stripped = line.strip()
        if re.match(r"^(\d+\.|[-*])\s+", stripped):
            if not in_list:
                lines.append("<ul>")
                in_list = True
            lines.append(f"<li>{re.sub(r'^(\\d+\\.|[-*])\\s+', '', stripped)}</li>")
        else:
            if in_list:
                lines.append("</ul>")
                in_list = False
            if stripped:
                lines.append(f"<p>{stripped}</p>")
    if in_list:
        lines.append("</ul>")
    return "".join(lines)


def detail_html(section: dict[str, Any], key: str, md_key: str | None = None) -> str:
    rendered = blocks(section.get(key))
    if rendered:
        return rendered
    return md_fallback(section.get(md_key or ""))


def fetch_detail(slug: str, session: requests.Session) -> dict[str, Any] | None:
    payload = get_json(session, DETAIL_URL, {"slug": slug, "lang": "en"})
    data = payload.get("data") or {}
    en = data.get("en") or {}
    basic = en.get("basicDetails") or {}
    content = en.get("schemeContent") or {}
    eligibility = en.get("eligibilityCriteria") or {}
    if not basic.get("schemeName"):
        return None

    scheme_id = data.get("_id") or ""
    docs_html = ""
    faqs: list[dict[str, str]] = []
    if scheme_id:
        try:
            docs = get_json(session, DOCS_URL.format(scheme_id=scheme_id), {"lang": "en"})
            docs_html = blocks(
                ((docs.get("data") or {}).get("en") or {}).get("documents_required")
            )
        except Exception:
            pass
        try:
            faq_payload = get_json(session, FAQS_URL.format(scheme_id=scheme_id), {"lang": "en"})
            for faq in (((faq_payload.get("data") or {}).get("en") or {}).get("faqs") or []):
                answer = blocks(faq.get("answer")) or md_fallback(faq.get("answer_md"))
                if faq.get("question"):
                    faqs.append({"q": str(faq["question"]), "a": answer})
        except Exception:
            pass

    state_obj = basic.get("state") or {}
    states = []
    if isinstance(state_obj, dict) and state_obj.get("label"):
        states = [state_obj["label"]]
    if not states:
        raw_states = basic.get("beneficiaryState") or []
        states = [raw_states] if isinstance(raw_states, str) else list(raw_states)
    level_obj = basic.get("level") or {}
    level = level_obj.get("label") or ""
    level_value = level_obj.get("value") or ""
    if level_value == "central" or level == "Central":
        level_label = "Central"
    elif "Andhra Pradesh" in states:
        level_label = "Andhra Pradesh"
    else:
        level_label = "State/UT"
    categories = [c.get("label", "") for c in (basic.get("schemeCategory") or []) if isinstance(c, dict)]
    subcategories = [c.get("label", "") for c in (basic.get("schemeSubCategory") or []) if isinstance(c, dict)]
    targets = [c.get("label", "") for c in (basic.get("targetBeneficiaries") or []) if isinstance(c, dict)]
    scheme_type = (basic.get("schemeType") or {}).get("label") or ""
    ministry = (basic.get("nodalMinistryName") or {}).get("label") or ""
    department = (basic.get("nodalDepartmentName") or {}).get("label") or ""
    references = []
    for ref in content.get("references") or []:
        if isinstance(ref, dict) and ref.get("title"):
            url = str(ref.get("url") or "")
            if re.match(r"^https?://", url):
                references.append({"title": str(ref["title"]), "url": url})

    application = []
    for entry in en.get("applicationProcess") or []:
        if not isinstance(entry, dict):
            continue
        application.append(
            {
                "mode": entry.get("mode") or "Application process",
                "html": blocks(entry.get("process")) or md_fallback(entry.get("process_md")),
            }
        )

    def clean(value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    detail = {
        "slug": slug,
        "name": clean(basic.get("schemeName") or ""),
        "shortTitle": clean(basic.get("schemeShortTitle") or ""),
        "level": level_label,
        "levelRaw": level,
        "states": states,
        "ministry": ministry,
        "department": department,
        "categories": categories,
        "subcategories": subcategories,
        "tags": basic.get("tags") or [],
        "schemeFor": basic.get("schemeFor") or "",
        "targets": targets,
        "schemeType": scheme_type,
        "dbt": bool(basic.get("dbtScheme")),
        "openDate": basic.get("schemeOpenDate") or "",
        "closeDate": basic.get("schemeCloseDate") or "",
        "brief": content.get("briefDescription") or "",
        "benefitsHtml": detail_html(content, "benefits", "benefits_md"),
        "detailedHtml": detail_html(content, "detailedDescription", "detailedDescription_md"),
        "eligibilityHtml": detail_html(eligibility, "eligibilityDescription", "eligibilityDescription_md"),
        "exclusionsHtml": detail_html(content, "exclusions", "exclusions_md"),
        "application": [x for x in application if x["html"]],
        "documentsHtml": docs_html,
        "faqs": faqs,
        "references": references,
        "officialUrl": PUBLIC_SCHEME_URL.format(slug=slug),
    }
    for key in ("ministry", "department", "schemeFor", "schemeType"):
        detail[key] = clean(detail[key])
    for key in ("categories", "subcategories", "tags", "targets", "states"):
        detail[key] = [str(value).strip() for value in detail[key]]
    return detail


def summary(detail: dict[str, Any]) -> dict[str, Any]:
    return {
        "slug": detail["slug"],
        "name": detail["name"],
        "shortTitle": detail["shortTitle"],
        "level": detail["level"],
        "states": detail["states"],
        "ministry": detail["ministry"],
        "department": detail["department"],
        "categories": detail["categories"],
        "subcategories": detail["subcategories"],
        "tags": detail["tags"],
        "schemeFor": detail["schemeFor"],
        "targets": detail["targets"],
        "schemeType": detail["schemeType"],
        "dbt": detail["dbt"],
        "openDate": detail["openDate"],
        "closeDate": detail["closeDate"],
        "brief": detail["brief"],
        "officialUrl": detail["officialUrl"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Limit schemes for a quick test")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    DATA.mkdir(parents=True, exist_ok=True)
    SCHEMES.mkdir(parents=True, exist_ok=True)
    session = requests.Session()

    print("Fetching myScheme catalogue...")
    hits = search_schemes(session, AP_QUERY) + search_schemes(session, CENTRAL_QUERY)
    by_slug: dict[str, dict[str, Any]] = {}
    for hit in hits:
        fields = hit.get("fields") or {}
        slug = fields.get("slug")
        if slug and slug not in by_slug:
            by_slug[slug] = fields
    slugs = list(by_slug)
    if args.limit:
        slugs = slugs[: args.limit]
    print(f"Found {len(by_slug)} unique schemes; fetching {len(slugs)} details...")

    details: list[dict[str, Any]] = []
    failures: list[str] = []

    def worker(slug: str) -> tuple[str, dict[str, Any] | None, str | None]:
        local = requests.Session()
        try:
            return slug, fetch_detail(slug, local), None
        except Exception as exc:  # noqa: BLE001
            return slug, None, str(exc)
        finally:
            local.close()

    with ThreadPoolExecutor(max_workers=max(args.workers, 1)) as pool:
        futures = {pool.submit(worker, slug): slug for slug in slugs}
        for index, future in enumerate(as_completed(futures), 1):
            slug, detail, error = future.result()
            if detail:
                details.append(detail)
                (SCHEMES / f"{slug}.json").write_text(
                    json.dumps(detail, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf-8",
                )
            else:
                failures.append(slug)
                print(f"  ! {slug}: {error}")
            if index % 25 == 0 or index == len(slugs):
                print(f"  {index}/{len(slugs)}")

    details.sort(key=lambda x: (x["level"] != "Andhra Pradesh", x["name"].lower()))
    summaries = [summary(d) for d in details]
    catalog_path = DATA / "catalog.json"
    if not args.limit and catalog_path.exists():
        try:
            old_payload = json.loads(catalog_path.read_text(encoding="utf-8"))
            old_schemes = old_payload.get("schemes", [])
            new_by_slug = {item["slug"]: item for item in summaries}
            merged = [new_by_slug.get(item.get("slug"), item) for item in old_schemes]
            seen = {item.get("slug") for item in old_schemes}
            merged.extend(item for item in summaries if item["slug"] not in seen)
            merged.sort(key=lambda x: (x.get("level") != "Andhra Pradesh", (x.get("name") or "").lower()))
            summaries = merged
            print(f"Kept {len(old_schemes)} existing catalogue entries; merged to {len(summaries)}")
        except Exception as exc:  # noqa: BLE001
            print(f"Could not merge existing catalogue: {exc}")
    catalog = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "myScheme (Government of India)",
        "total": len(summaries),
        "apCount": sum(1 for d in summaries if d["level"] == "Andhra Pradesh"),
        "centralCount": sum(1 for d in summaries if d["level"] == "Central"),
        "schemes": summaries,
    }
    catalog_path.write_text(
        json.dumps(catalog, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"Wrote {len(details)} scheme files; {len(failures)} failures")
    if failures:
        print("Failed slugs:", ", ".join(failures[:20]))
    return 0 if details else 1


if __name__ == "__main__":
    raise SystemExit(main())
