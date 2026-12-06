"""Unified configuration loading and schema validation for Job Hunter.

The schema below is the single source of truth for config keys; the prose
config tables that used to live in CLAUDE.md/SKILL.md were deleted in its favour.
"""

import json
import sys
from pathlib import Path

DEFAULT_CONFIG_PATH = "~/.config/job-hunter/config.json"

# key -> (accepted types, allowed values or None)
TOP_LEVEL_SCHEMA: dict[str, tuple[tuple[type, ...], tuple | None]] = {
    "jsearch_api_key": ((str,), None),
    "search_provider": ((str,), ("jobspy", "jsearch")),
    "resume_path": ((str,), None),
    "obsidian_vault": ((str,), None),
    "user_name": ((str,), None),
    "min_score": ((int,), None),
    "search": ((dict,), None),
}
SEARCH_SCHEMA: dict[str, tuple[tuple[type, ...], tuple | None]] = {
    "keywords": ((list,), None),
    "location": ((str,), None),
    "remote": ((bool,), None),
    "time_range": ((str,), ("day", "week", "month", "year")),
    "max_results_per_query": ((int,), None),
    "job_domains": ((list,), None),
    "linkedin_fetch_description": ((bool,), None),
    "request_delay": ((int, float), None),
    "proxies": ((list,), None),
    "user_agent": ((str,), None),
    "country_indeed": ((str,), None),
}


def _check(section: dict, schema: dict, prefix: str) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for one config section."""
    errors, warnings = [], []
    for key, value in section.items():
        if key not in schema:
            warnings.append(f"unknown config key '{prefix}{key}' (typo?) — ignored")
            continue
        types, allowed = schema[key]
        # bool is a subclass of int; don't let True pass as an int field
        if isinstance(value, bool) and bool not in types:
            errors.append(f"'{prefix}{key}' must be {types[0].__name__}, got bool")
        elif not isinstance(value, types):
            errors.append(f"'{prefix}{key}' must be {types[0].__name__}, got {type(value).__name__}")
        elif allowed is not None and value not in allowed:
            errors.append(f"'{prefix}{key}' must be one of {list(allowed)}, got {value!r}")
    return errors, warnings


def check_config(config: dict) -> tuple[list[str], list[str]]:
    """Validate config shape. Returns (errors, warnings); does not touch the filesystem."""
    errors, warnings = _check(config, TOP_LEVEL_SCHEMA, "")
    search = config.get("search", {})
    if isinstance(search, dict):
        e, w = _check(search, SEARCH_SCHEMA, "search.")
        errors += e
        warnings += w
    min_score = config.get("min_score")
    if isinstance(min_score, int) and not isinstance(min_score, bool) and not 0 <= min_score <= 100:
        errors.append(f"'min_score' must be within 0-100, got {min_score}")
    mrq = search.get("max_results_per_query") if isinstance(search, dict) else None
    if isinstance(mrq, int) and not isinstance(mrq, bool) and mrq < 1:
        errors.append(f"'search.max_results_per_query' must be >= 1, got {mrq}")
    return errors, warnings


def load_config(config_path: str = DEFAULT_CONFIG_PATH) -> dict:
    """Load configuration from JSON file; exit with a clear message if it is invalid."""
    path = Path(config_path).expanduser()
    if not path.exists():
        print(f"Error: Config file not found at {path}", file=sys.stderr)
        print("Run setup_config.py to create configuration.", file=sys.stderr)
        sys.exit(1)

    with open(path) as f:
        config = json.load(f)

    errors, warnings = check_config(config)
    for w in warnings:
        print(f"Config warning: {w}", file=sys.stderr)
    if errors:
        for e in errors:
            print(f"Config error: {e}", file=sys.stderr)
        sys.exit(1)
    return config


def get_user_info(config: dict) -> dict:
    """Extract user info from config."""
    return {
        "name": config.get("user_name", ""),
        "resume_path": config.get("resume_path", ""),
    }
