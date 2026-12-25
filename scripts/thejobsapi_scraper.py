"""Manual US job search via The Jobs API, using the shared job-tracker schema."""

import os
from datetime import datetime

import httpx

from common.dedup import deduplicate_jobs, filter_seen_jobs, generate_job_id

WINDOWS = {"day": "24h", "week": "7d", "month": "30d"}


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _salary(value):
    if not isinstance(value, dict) or not value.get("currency") or not value.get("period"):
        return ""
    high = value.get("max")
    if not value.get("min") and isinstance(high, (float, int)) and high > 0:
        return f"{value['currency']} up to {high} / {value['period']}"
    amounts = [str(value[k]) for k in ("min", "max") if isinstance(value.get(k), (float, int))]
    return f"{value['currency']} {'-'.join(amounts)} / {value['period']}" if amounts else ""


def normalize_job(row):
    if not isinstance(row, dict) or row.get("country", "US") != "US":
        return None
    title, company = _text(row.get("title")), _text(row.get("organization"))
    url = _text(row.get("url"))
    if not title or not company or not url.startswith(("https://", "http://")) or row.get("status", "active") != "active":
        return None
    locations = row.get("locations") or []
    types = row.get("employment_types") or []
    if not isinstance(locations, list) or not isinstance(types, list):
        return None
    job = {
        "title": title,
        "company": company,
        "location": "; ".join(_text(p.get("label")) for p in locations if isinstance(p, dict)),
        "description": _text(row.get("description_text")),
        "url": url,
        "posted_date": _text(row.get("posted_at")),
        "salary": _salary(row.get("salary")),
        "employment_type": ", ".join(t.lower().replace("_", " ") for t in types if isinstance(t, str)),
        "experience_level": "",
        "remote": row.get("remote") is True,
        "source": "thejobsapi",
        "scraped_at": datetime.now().isoformat(),
    }
    job["id"] = generate_job_id(job)
    return job


def _pages(client, url, params, remaining):
    for _ in range(3):
        response = client.get(url, params={**params, "limit": remaining})
        if response.status_code == 429:
            raise RuntimeError("The Jobs API rate limit or account allowance reached")
        if response.status_code != 200:
            raise RuntimeError(f"The Jobs API returned HTTP {response.status_code}")
        page = response.json()
        if not isinstance(page, dict) or not isinstance(page.get("jobs"), list):
            raise RuntimeError("Invalid response from The Jobs API")
        rows = page["jobs"][:remaining]
        yield from rows
        remaining -= len(rows)
        cursor = page.get("next_cursor")
        if not remaining or not isinstance(cursor, str) or not cursor or cursor == params.get("cursor"):
            break
        params["cursor"] = cursor


def scrape_jobs(config, keywords=None, location=None, skip_seen=True, *, demo):
    search = config.get("search", {})
    terms = keywords or search.get("keywords", [])
    if not terms or not all(_text(term) for term in terms):
        raise ValueError("Specify at least one non-empty search keyword")
    limit = min(search.get("max_results_per_query", 10), 100)
    params = {}
    headers = {}
    url = "https://api.thejobsapi.com/v1/demo/jobs"
    if not demo:
        key = os.environ.get("THEJOBSAPI_KEY", "").strip()
        if not key:
            raise ValueError("Set THEJOBSAPI_KEY or use --provider thejobsapi-demo")
        url = "https://api.thejobsapi.com/v1/jobs"
        headers["Authorization"] = f"Bearer {key}"
        params.update(country="US", description="text")
        window = WINDOWS.get(search.get("time_range", "week"))
        if window:
            params["window"] = window

    city = search.get("location", "") if location is None else location
    if city.strip():
        params["city"] = city.strip()
    if search.get("remote"):
        params["remote"] = "true"

    jobs = []
    try:
        with httpx.Client(headers=headers, timeout=15) as client:
            for term in terms:
                for row in _pages(client, url, {**params, "title": term.strip()}, limit):
                    if job := normalize_job(row):
                        jobs.append(job)
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError("The Jobs API request failed") from exc
    jobs = deduplicate_jobs(jobs)
    if skip_seen and config.get("obsidian_vault"):
        jobs = filter_seen_jobs(jobs, config["obsidian_vault"])
    return sorted(jobs, key=lambda job: job["posted_date"], reverse=True)
