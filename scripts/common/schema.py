"""Typed contracts for the job pipeline.

These types replace the prose "Job Schema" that used to live in CLAUDE.md.
tests/test_schema.py asserts every provider emits exactly RAW_JOB_KEYS.
"""

from typing import TypedDict


class Job(TypedDict):
    """A job as emitted by any search provider (run_search.py output)."""

    title: str
    company: str
    location: str
    description: str
    url: str
    posted_date: str
    salary: str
    employment_type: str
    experience_level: str
    remote: bool
    source: str
    scraped_at: str
    id: str  # 12 hex chars of md5(url); falls back to title-company-location


class ScoredJob(Job, total=False):
    """Fields added by score_jobs.py (match_*) and rerank.py apply (ai_*, final_score)."""

    match_score: int  # 0-100, keyword score
    match_reason: str
    ai_score: int  # 0-100, holistic score from the re-rank step
    ai_reason: str  # <= AI_REASON_MAX chars
    final_score: int  # ai_score when present, else match_score


RAW_JOB_KEYS: frozenset[str] = frozenset(Job.__annotations__)
AI_REASON_MAX = 80
