#!/usr/bin/env python3
"""
AI re-rank helper — lets Claude judge resume-vs-job fit beyond keyword matching.

Keyword scoring (score_jobs.py) is fast and free but literal: it can't tell
"we use Python to build Excel macros" from "ML platform team". This module
prepares a compact packet of the top-N keyword-scored jobs plus the resume,
which the Claude session running the skill reads and scores holistically.
No API key needed — the reasoning happens in the skill session itself.

Two subcommands:

  prep   Build a markdown packet for Claude to read.
         python rerank.py prep -i /tmp/scored.json --config CONFIG \
             -o /tmp/rerank_packet.md --top 30

  apply  Merge Claude's scores back and re-sort the jobs file.
         python rerank.py apply -i /tmp/scored.json -r /tmp/rerank_scores.json \
             -o /tmp/scored.json

The scores file (written by Claude) maps job id → score/reason:
    {
      "a1b2c3d4e5f6": {"ai_score": 88, "ai_reason": "Strong healthcare + Python overlap"},
      ...
    }

After apply, each job gains `final_score` (= ai_score when present, else
match_score) and the list is re-sorted by final_score descending, so tracker
row numbers still align with cover-letter --indices.
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common.config import load_config
from common.job_scoring import load_resume_text
from common.schema import AI_REASON_MAX

DEFAULT_TOP = 30
RESUME_CHARS = 4000
DESCRIPTION_CHARS = 1200


def cmd_prep(args) -> None:
    with open(Path(args.input).expanduser()) as f:
        jobs = json.load(f)

    resume_text = ""
    if args.resume:
        resume_text = load_resume_text(args.resume)
    elif args.config:
        config = load_config(args.config)
        if config.get("resume_path"):
            resume_text = load_resume_text(config["resume_path"])

    top = jobs[: args.top]
    lines = [
        "# Re-rank Packet",
        "",
        "Score each job 0-100 for fit against the resume below. Judge holistically:",
        "seniority match, domain overlap, day-to-day work vs. candidate strengths —",
        "not keyword presence. A job can keyword-match heavily and still be a bad fit.",
        "",
        "## Resume",
        "",
        resume_text[:RESUME_CHARS] if resume_text else "(resume unavailable — score on job quality and internal consistency only)",
        "",
        "## Jobs",
        "",
    ]
    for i, job in enumerate(top, 1):
        desc = (job.get("description") or "").strip()
        if len(desc) > DESCRIPTION_CHARS:
            desc = desc[:DESCRIPTION_CHARS] + " …[truncated]"
        lines += [
            f"### Job {i} — id: `{job.get('id', '')}`",
            f"- **Title:** {job.get('title', '')}",
            f"- **Company:** {job.get('company', '')}",
            f"- **Location:** {job.get('location', '')} | Remote: {'Yes' if job.get('remote') else 'No'}",
            f"- **Salary:** {job.get('salary') or 'n/a'} | Keyword score: {job.get('match_score', 'n/a')}",
            "",
            desc if desc else "(no description available — score conservatively from title/company)",
            "",
        ]

    lines += [
        "## Required output",
        "",
        "Write a JSON file mapping every job id above to its score:",
        "",
        "```json",
        f'{{"<id>": {{"ai_score": <int 0-100>, "ai_reason": "<one line, max {AI_REASON_MAX} chars>"}}}}',
        "```",
        "",
        f"Then run: rerank.py apply -i {args.input} -r <scores.json> --top {args.top}",
        "(apply rejects missing/unknown ids, non-integer scores and long reasons).",
    ]

    out = "\n".join(lines)
    if args.output:
        out_path = Path(args.output).expanduser()
        out_path.write_text(out)
        os.chmod(out_path, 0o600)  # resume excerpt; restrict to owner
        print(f"Wrote re-rank packet with {len(top)} jobs to {args.output}")
    else:
        print(out)


def validate_scores(jobs: list[dict], scores: dict, top: int) -> list[str]:
    """Return problems with an AI scores file; empty list means it is valid.

    Enforces the contract stated in the packet: every packet job (top-N by
    keyword score) is scored, no unknown ids, integer 0-100, short reason.
    """
    problems = []
    if not isinstance(scores, dict):
        return ["scores file must be a JSON object mapping job id -> {ai_score, ai_reason}"]
    by_keyword = sorted(jobs, key=lambda j: j.get("match_score", 0), reverse=True)
    packet_ids = {j.get("id", "") for j in by_keyword[:top]}
    known_ids = {j.get("id", "") for j in jobs}
    missing = sorted(packet_ids - set(scores))
    if missing:
        problems.append(f"{len(missing)} packet job id(s) have no score: {', '.join(missing)}")
    for job_id, entry in scores.items():
        if job_id not in known_ids:
            problems.append(f"unknown job id {job_id!r} (not in {top}-job packet input)")
            continue
        if not isinstance(entry, dict):
            problems.append(f"{job_id}: value must be an object with ai_score and ai_reason")
            continue
        ai = entry.get("ai_score")
        if isinstance(ai, bool) or not isinstance(ai, int) or not 0 <= ai <= 100:
            problems.append(f"{job_id}: ai_score must be an integer 0-100, got {ai!r}")
        reason = entry.get("ai_reason")
        if not isinstance(reason, str) or not reason.strip():
            problems.append(f"{job_id}: ai_reason must be a non-empty string")
        elif len(reason) > AI_REASON_MAX:
            problems.append(f"{job_id}: ai_reason is {len(reason)} chars (max {AI_REASON_MAX})")
    return problems


def cmd_apply(args) -> None:
    with open(Path(args.input).expanduser()) as f:
        jobs = json.load(f)
    with open(Path(args.scores).expanduser()) as f:
        scores = json.load(f)

    problems = validate_scores(jobs, scores, args.top)
    if problems:
        print("Scores file rejected — fix these and re-run apply:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        sys.exit(2)

    applied = 0
    for job in jobs:
        entry = scores.get(job.get("id", ""))
        if entry:
            job["ai_score"] = entry["ai_score"]
            job["ai_reason"] = entry["ai_reason"]
            job["final_score"] = entry["ai_score"]
            applied += 1
        else:
            job["final_score"] = job.get("match_score", 0)

    jobs.sort(key=lambda j: j.get("final_score", 0), reverse=True)

    output_path = Path(args.output or args.input).expanduser()
    output_path.write_text(json.dumps(jobs, indent=2, default=str))
    print(f"Applied AI scores to {applied}/{len(jobs)} jobs; re-sorted by final_score → {output_path}")
    print(f"Next: write_tracker.py -i {output_path} --config <config>")


def main():
    parser = argparse.ArgumentParser(description="Prepare/apply AI re-ranking of scored jobs")
    sub = parser.add_subparsers(dest="command", required=True)

    prep = sub.add_parser("prep", help="Build markdown packet for Claude to read")
    prep.add_argument("--input", "-i", required=True, help="Scored jobs JSON")
    prep.add_argument("--config", default="~/.config/job-hunter/config.json")
    prep.add_argument("--resume", help="Resume path (overrides config)")
    prep.add_argument("--top", type=int, default=DEFAULT_TOP, help=f"Jobs to include (default {DEFAULT_TOP})")
    prep.add_argument("--output", "-o", help="Packet output path (default: stdout)")
    prep.set_defaults(func=cmd_prep)

    apply_p = sub.add_parser("apply", help="Merge Claude's scores back into jobs JSON")
    apply_p.add_argument("--input", "-i", required=True, help="Scored jobs JSON")
    apply_p.add_argument("--scores", "-r", required=True, help="JSON of id → {ai_score, ai_reason}")
    apply_p.add_argument("--output", "-o", help="Output path (default: overwrite input)")
    apply_p.add_argument("--top", type=int, default=DEFAULT_TOP,
                         help=f"Packet size used in prep; all of these must be scored (default {DEFAULT_TOP})")
    apply_p.set_defaults(func=cmd_apply)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
