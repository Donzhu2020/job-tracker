---
name: job-hunter
description: |
  Search jobs (JobSpy/JSearch), score them against the user's resume, AI re-rank,
  and save a ranked Job Tracker to Obsidian; cover letters only for rows the user picks.
  Triggers: /job-hunt, "find jobs", "job search", "hunt for jobs"
---

Scripts: ~/.claude/skills/job-hunter/scripts/ · python: ~/.venv/job-hunter/bin/python3 · config: ~/.config/job-hunter/config.json. Each script prints its next step.

1. run_search.py --config CONFIG -o jobs.json (pass /job-hunt --keywords / --location through)
2. score_jobs.py -i jobs.json -o scored.json --config CONFIG
3. rerank.py prep -i scored.json -o packet.md --config CONFIG; read the packet and judge every job yourself (seniority, domain, real day-to-day work, not keyword counts); write the scores JSON; rerank.py apply. Skip only in unattended runs.
4. write_tracker.py -i scored.json --config CONFIG
5. Stop. Report the tracker file and row count, and ask which rows they want cover letters for. Never choose rows for them.
6. After they answer: generate_cover_letters.py --indices "ROWS" --config CONFIG
