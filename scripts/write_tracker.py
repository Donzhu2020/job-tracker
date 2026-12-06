#!/usr/bin/env python3
"""
Write the daily Job Tracker markdown file to the Obsidian vault.

Reads scored jobs JSON, filters by minimum score, and writes
"Job Tracker - YYYY-MM-DD.md". Idempotent: if today's tracker already
exists it is left untouched (use --force to overwrite).

Usage:
    python write_tracker.py -i /tmp/scored.json --config ~/.config/job-hunter/config.json
    python write_tracker.py -i /tmp/scored.json --vault ~/Vault/job-hunter --min-score 60
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common.config import load_config
from common.paths import tracker_snapshot_path

DEFAULT_MIN_SCORE = 70


def _score(job: dict) -> int:
    """Final score if AI re-ranking ran, else keyword score."""
    return job.get("final_score", job.get("match_score", 0))


def build_tracker(jobs: list[dict], min_score: int, day: str) -> tuple[str, list[dict]]:
    """Return (markdown content, included jobs in row order: row #i == rows[i-1])."""
    filtered = [j for j in jobs if _score(j) > min_score]
    has_ai = any("ai_score" in j for j in jobs)

    header = "| # | Score | Title | Company | Salary | Remote | Source | Link |"
    sep = "|---|-------|-------|---------|--------|--------|--------|------|"
    if has_ai:
        header = "| # | Score | Title | Company | Salary | Remote | Source | Why | Link |"
        sep = "|---|-------|-------|---------|--------|--------|--------|-----|------|"

    lines = [
        f"# Job Tracker - {day}",
        "",
        f"**Jobs with score > {min_score}:** {len(filtered)} of {len(jobs)} found today"
        + (" _(AI re-ranked)_" if has_ai else ""),
        "",
        header,
        sep,
    ]
    for i, job in enumerate(filtered, 1):
        title = (job.get("title") or "N/A").replace("|", "-")[:50]
        company = (job.get("company") or "-").replace("|", "-")[:30]
        score = _score(job)
        salary = job.get("salary") or "-"
        remote = "Yes" if job.get("remote") else "No"
        source = (job.get("source") or "-").capitalize()
        url = job.get("url") or "#"
        if has_ai:
            why = (job.get("ai_reason") or "-").replace("|", "-")[:80]
            lines.append(
                f"| {i} | {score} | {title} | {company} | {salary} | {remote} | {source} | {why} | [Apply]({url}) |"
            )
        else:
            lines.append(
                f"| {i} | {score} | {title} | {company} | {salary} | {remote} | {source} | [Apply]({url}) |"
            )
    return "\n".join(lines) + "\n", filtered


def main():
    parser = argparse.ArgumentParser(description="Write Job Tracker markdown to Obsidian")
    parser.add_argument("--input", "-i", required=True, help="Scored jobs JSON file")
    parser.add_argument("--config", default="~/.config/job-hunter/config.json")
    parser.add_argument("--vault", help="Override Obsidian vault path")
    parser.add_argument("--min-score", type=int, help="Override minimum score (default from config, else 70)")
    parser.add_argument("--force", action="store_true", help="Overwrite existing tracker")

    args = parser.parse_args()

    vault = args.vault
    min_score = args.min_score
    if not vault or min_score is None:
        config = load_config(args.config)
        vault = vault or config.get("obsidian_vault", "")
        if min_score is None:
            min_score = config.get("min_score", DEFAULT_MIN_SCORE)

    if not vault:
        print("Error: no Obsidian vault configured (obsidian_vault in config or --vault)",
              file=sys.stderr)
        sys.exit(1)

    vault_path = Path(vault).expanduser()
    vault_path.mkdir(parents=True, exist_ok=True)

    today = date.today().isoformat()
    tracker_path = vault_path / f"Job Tracker - {today}.md"

    if tracker_path.exists() and not args.force:
        print(f"Tracker already exists for today, skipping: {tracker_path}")
        return

    with open(Path(args.input).expanduser()) as f:
        jobs = json.load(f)

    content, rows = build_tracker(jobs, min_score, today)
    tracker_path.write_text(content)
    snapshot = tracker_snapshot_path(today)
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    snapshot.write_text(json.dumps(rows, indent=2, default=str))
    print(f"Saved {len(rows)} jobs (score > {min_score}) to {tracker_path}")
    print("STOP: ask the user which row numbers they want cover letters for. "
          "Only after they answer: generate_cover_letters.py --indices \"<their numbers>\"")


if __name__ == "__main__":
    main()
