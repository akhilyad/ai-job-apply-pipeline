"""Multi-tenant job scraping service for Workday & Direct Career Portals (LinkedIn excluded)."""

from __future__ import annotations

import re
import time
from urllib.parse import urljoin, urlparse
import httpx
from app.services.matcher import EXCLUDE_EMPLOYMENT_TERMS, score_job_against_profile


def parse_workday_cxs_endpoint(portal_domain: str, search_url: str = "") -> tuple[str, str, str] | None:
    """Derive (origin, tenant, site) for Workday CXS API from a URL or domain."""
    raw = (search_url or f"https://{portal_domain}").strip()
    if not raw.startswith("http"):
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    host = parsed.netloc or portal_domain
    if not host:
        return None
    origin = f"{parsed.scheme or 'https'}://{host}"
    parts = [p for p in parsed.path.split("/") if p]
    # Remove locale token such as en-US / de-DE
    non_locale = [p for p in parts if not re.match(r"^[a-z]{2}-[A-Z]{2}$", p)]
    if "myworkdaysite.com" in host and len(non_locale) >= 3 and non_locale[0] == "recruiting":
        tenant = non_locale[1]
        site = non_locale[2]
    else:
        tenant = host.split(".")[0]
        site = non_locale[0] if non_locale and non_locale[0].lower() != "login" else "External_Career_Page"
    return origin, tenant, site


def _location_matches(loc_text: str, location_filter: str) -> bool:
    if not location_filter:
        return True
    loc_l = (loc_text or "").lower().strip()
    if not loc_l:
        return True
    flt_l = location_filter.lower().strip()
    if flt_l in ("germany", "de", "deutschland"):
        if "germany" in loc_l or "deutschland" in loc_l or re.search(r",\s*de\b", loc_l):
            return True
        if any(
            non_de in loc_l
            for non_de in (
                "united states", "usa", "wisconsin", "california", "texas", "mexico",
                "china", "india", "canada", "brazil", "united kingdom", "saudi", "uae",
                "australia", "japan", "poland", "france", "italy", "spain",
            )
        ):
            return False
        return bool(
            re.search(
                r"(?:^|[\s,])(berlin|munich|münchen|hamburg|frankfurt|stuttgart|cologne|köln|"
                r"düsseldorf|mannheim|hannover|nuremberg|nürnberg|leipzig|dresden|essen|"
                r"dortmund|bremen|karlsruhe|augsburg|regensburg|bad homburg|"
                r"friedrichshafen|ratingen|ladenburg)\b",
                loc_l,
            )
        )
    return flt_l in loc_l


def scrape_workday_cxs(
    portal_domain: str,
    search_url: str = "",
    company_name: str = "",
    location_filter: str = "Germany",
    keywords: list[str] | None = None,
    limit: int = 20,
) -> list[dict]:
    """Query Workday's CXS JSON search endpoint with location fallback and HTTP 429 backoff."""
    info = parse_workday_cxs_endpoint(portal_domain, search_url)
    if not info:
        return []
    origin, tenant, site = info
    cxs_url = f"{origin}/wday/cxs/{tenant}/{site}/jobs"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
    }

    search_terms = [t.strip() for t in (keywords or []) if t and t.strip()]
    search_text = f"{search_terms[0]} {location_filter}".strip() if (search_terms and location_filter) else (location_filter or " ".join(search_terms[:2])).strip()

    def _query_cxs(client: httpx.Client, q_text: str) -> dict:
        payload = {"appliedFacets": {}, "limit": min(limit, 20), "offset": 0, "searchText": q_text}
        for attempt in range(2):
            resp = client.post(cxs_url, json=payload, headers=headers)
            if resp.status_code == 429 and attempt == 0:
                time.sleep(3.5)
                continue
            resp.raise_for_status()
            return resp.json()
        return {}

    with httpx.Client(timeout=18.0, follow_redirects=True) as client:
        data = _query_cxs(client, search_text)
        postings = (data or {}).get("jobPostings") or []
        if not postings and location_filter and search_text != location_filter:
            data = _query_cxs(client, location_filter)
            postings = (data or {}).get("jobPostings") or []
        if not postings and location_filter:
            data = _query_cxs(client, "")
            postings = (data or {}).get("jobPostings") or []
        results = []
        for item in postings:
            title = (item.get("title") or "").strip()
            ext_path = item.get("externalPath") or ""
            loc = (item.get("locationsText") or "").strip()
            posted = (item.get("postedOn") or "").strip()
            if not title or any(ex in title.lower() for ex in EXCLUDE_EMPLOYMENT_TERMS):
                continue
            if not _location_matches(loc, location_filter):
                continue

            bullet_fields = item.get("bulletFields") or []
            jid = next((b for b in bullet_fields if re.match(r"^(?:JR|R)?\d{4,}$", str(b))), "")
            if not jid:
                m = re.search(r"(JR\d+|R\d+|\b\d{5,8}\b)", f"{ext_path} {' '.join(map(str, bullet_fields))}")
                jid = m.group(1) if m else re.sub(r"[^A-Za-z0-9]+", "_", title)[:24]

            job_url = urljoin(f"{origin}/{site}/", ext_path.lstrip("/")) if ext_path else (search_url or origin)
            jd_text = ""
            if ext_path and len(results) < min(limit, 10):
                try:
                    detail_url = f"{origin}/wday/cxs/{tenant}/{site}{ext_path}"
                    dresp = client.get(detail_url, headers={"Accept": "application/json", "User-Agent": headers["User-Agent"]})
                    if dresp.status_code == 200:
                        djson = dresp.json()
                        jd_info = djson.get("jobPostingInfo") or {}
                        raw_desc = jd_info.get("jobDescription") or ""
                        jd_text = re.sub(r"<[^>]+>", " ", raw_desc)
                        jd_text = re.sub(r"\s+", " ", jd_text).strip()
                except Exception:
                    pass

            results.append(
                {
                    "external_job_id": jid,
                    "portal_type": "workday",
                    "portal_domain": urlparse(job_url).netloc or portal_domain,
                    "company": company_name or tenant.upper(),
                    "title": title,
                    "location": loc or location_filter or "Remote",
                    "employment_type": "Full-time",
                    "posted_label": posted or "Posted Recently",
                    "job_url": job_url,
                    "apply_url": job_url,
                    "jd_text": jd_text,
                }
            )
        return results


def scrape_tesla_direct(location_filter: str = "Germany", limit: int = 20) -> list[dict]:
    """Query Tesla public careers API directly (site=DE when Germany)."""
    site_code = "DE" if (location_filter or "Germany").lower().startswith(("de", "germ")) else "US"
    url = f"https://www.tesla.com/cua-api/apps/careers/state?site={site_code}"
    headers = {"Accept": "application/json", "User-Agent": "Mozilla/5.0"}
    with httpx.Client(timeout=18.0, follow_redirects=True) as client:
        resp = client.get(url, headers=headers)
        resp.raise_for_status()
        payload = resp.json()

    listings = payload.get("listings") or payload.get("jobs") or payload.get("results") or []
    lookup_locs = (payload.get("lookup") or {}).get("locations") or {}
    results = []
    for item in listings:
        title = (item.get("t") or item.get("title") or "").strip()
        jid = str(item.get("id") or item.get("jobId") or "").strip()
        if not title or not jid or any(ex in title.lower() for ex in EXCLUDE_EMPLOYMENT_TERMS):
            continue
        loc_id = str(item.get("l") or item.get("location") or "")
        loc_raw = lookup_locs.get(loc_id, location_filter)
        loc = loc_raw if isinstance(loc_raw, str) else (location_filter or "Germany")
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        results.append(
            {
                "external_job_id": jid,
                "portal_type": "tesla",
                "portal_domain": "tesla.com",
                "company": "Tesla",
                "title": title,
                "location": loc,
                "employment_type": "Full-time",
                "posted_label": "Active",
                "job_url": f"https://www.tesla.com/careers/search/job/{slug}-{jid}",
                "apply_url": f"https://www.tesla.com/careers/search/job/apply/{jid}",
                "jd_text": f"{title} {item.get('dp') or item.get('department') or ''}".strip(),
            }
        )
        if len(results) >= limit:
            break
    return results


def scrape_non_linkedin_portal(
    portal_type: str,
    portal_domain: str,
    search_url: str = "",
    location_filter: str = "Germany",
    keywords: list[str] | None = None,
    limit: int = 15,
) -> list[dict]:
    """Scrape one portal cleanly; LinkedIn is explicitly excluded/eliminated."""
    pt = (portal_type or "").lower().strip()
    if pt == "linkedin" or "linkedin.com" in (portal_domain or "").lower() or "linkedin.com" in (search_url or "").lower():
        return []
    if pt == "workday" or "myworkday" in (portal_domain or "").lower() or "myworkday" in (search_url or "").lower():
        return scrape_workday_cxs(portal_domain, search_url=search_url, location_filter=location_filter, keywords=keywords, limit=limit)
    if pt == "tesla" or "tesla.com" in (portal_domain or "").lower():
        return scrape_tesla_direct(location_filter=location_filter, limit=limit)
    return []


def score_and_shortlist(
    raw_jobs: list[dict],
    skills: list[str],
    keywords: list[str],
    cv_text: str,
    min_score: int = 40,
) -> list[dict]:
    """Score scraped jobs and mark qualifying matches shortlisted."""
    out = []
    for item in raw_jobs:
        score, reasoning = score_job_against_profile(
            item.get("title", ""),
            item.get("jd_text", ""),
            skills,
            keywords,
            cv_text,
        )
        enriched = dict(item)
        enriched["match_score"] = score
        enriched["match_reasoning"] = reasoning
        enriched["shortlisted"] = score >= min_score and not reasoning.get("gate_warnings")
        out.append(enriched)
    out.sort(key=lambda x: x["match_score"], reverse=True)
    return out
