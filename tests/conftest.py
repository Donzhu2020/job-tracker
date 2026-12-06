"""Shared fixtures. Scripts import each other via sys.path, so mirror that here."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))


def make_job(**overrides) -> dict:
    """A schema-complete raw job; override any field."""
    from common.dedup import generate_job_id

    job = {
        "title": "Data Analyst",
        "company": "Acme Health",
        "location": "Boston, MA",
        "description": "Python and SQL for clinical data.",
        "url": "https://example.com/jobs/1",
        "posted_date": "2026-02-27",
        "salary": "",
        "employment_type": "fulltime",
        "experience_level": "",
        "remote": False,
        "source": "linkedin",
        "scraped_at": "2026-02-28T10:00:00",
    }
    job.update(overrides)
    if "id" not in overrides:  # derive id from the final url/title/company
        job["id"] = generate_job_id(job)
    return job


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Isolated HOME + XDG cache so tests never touch the real user dirs."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / ".cache"))
    return tmp_path


@pytest.fixture
def config_file(home):
    """A minimal valid config pointing at a temp vault and a .txt resume."""
    vault = home / "vault"
    vault.mkdir()
    resume = home / "resume.txt"
    resume.write_text("Python SQL machine learning healthcare EHR research PhD")
    cfg = {
        "search_provider": "jobspy",
        "resume_path": str(resume),
        "obsidian_vault": str(vault),
        "user_name": "Test User",
        "min_score": 70,
        "search": {"keywords": ["data analyst"], "location": "Boston, MA",
                   "remote": False, "time_range": "week", "max_results_per_query": 5,
                   "job_domains": ["linkedin.com"], "request_delay": 0},
    }
    path = home / "config.json"
    path.write_text(json.dumps(cfg))
    return path
