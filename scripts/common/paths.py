"""Filesystem locations shared between pipeline steps."""

import os
from pathlib import Path


def cache_dir() -> Path:
    """XDG cache dir for job-hunter state (tracker snapshots)."""
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "job-hunter"


def tracker_snapshot_path(day: str) -> Path:
    """JSON list whose element i-1 is row #i of 'Job Tracker - {day}.md'.

    generate_cover_letters.py --indices reads this, so tracker row numbers and
    cover-letter indices cannot drift apart.
    """
    return cache_dir() / f"tracker-{day}.json"
