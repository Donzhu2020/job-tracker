---
name: job-hunter
description: |
  Automated job hunting skill that searches jobs via JobSpy (LinkedIn guest API, free)
  and JSearch (RapidAPI/Google Jobs, 200 req/month free), matches them to your resume
  using scoring, generates personalized cover letters, and saves results to Obsidian.

  Triggers: /job-hunt, "find jobs", "job search", "hunt for jobs"
---

# Job Hunter Skill

Automates your job search: scrapes LinkedIn, Indeed, and 100+ job boards daily, scores every posting against your resume, optionally has Claude re-rank the top matches by actually reading them, and saves a ranked tracker to Obsidian. No LinkedIn account needed.

## Preview

<table>
  <tr>
    <td><img src="assets/xhs/01-cover.png" width="320"/></td>
    <td><img src="assets/xhs/02-features.png" width="320"/></td>
    <td><img src="assets/xhs/03-workflow.png" width="320"/></td>
  </tr>
  <tr>
    <td><img src="assets/xhs/04-setup.png" width="320"/></td>
    <td><img src="assets/xhs/05-output.png" width="320"/></td>
    <td><img src="assets/xhs/06-ending.png" width="320"/></td>
  </tr>
</table>

## How It Works

Two complementary providers run on a smart schedule:

| Provider | Source | Cost | Schedule |
|----------|--------|------|----------|
| **JobSpy** | LinkedIn guest API + Indeed | Free, no key | Every day |
| **JSearch** | Google Jobs aggregator (100+ boards) | 200 req/month free | Every 2 days |

On days both run, results are merged and deduplicated before scoring. On off-days, JobSpy runs alone. A single daily cron job handles everything automatically.

## Quick Start

### 1. Set up virtual environment

```bash
bash ~/.claude/skills/job-hunter/scripts/setup_venv.sh
```

### 2. Configure

```bash
~/.venv/job-hunter/bin/python3 ~/.claude/skills/job-hunter/scripts/setup_config.py
```

You'll be prompted for:
- **JSearch API key** — free at [rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) (JobSpy needs no key)
- Resume path (PDF, DOCX, or TXT)
- Obsidian vault path
- Search keywords and location

### 3. Run

```
/job-hunt
```

Or manually:
```bash
bash ~/.claude/skills/job-hunter/scripts/daily_job_hunt.sh
```

## Full Workflow

### Manual US search with The [Jobs API](https://thejobsapi.com/)

Try the shared sample of 500 US jobs, updated daily at midnight UTC. This command
needs no API key. It uses your existing config and writes a file for the scoring step.

```bash
python scripts/run_search.py --provider thejobsapi-demo --keywords engineer --location "" -o jobs.json
```

For full US search, set `THEJOBSAPI_KEY` in your environment and use
`--provider thejobsapi`. Each keyword searches job titles and counts against your
account. Each search reads up to `max_results_per_query` postings (default 10,
maximum 100) across at most three requests. The sample has no date filter. Full
search supports day, week and month windows. As with JSearch, year searches all dates.

Use a US city like `Austin, TX` or pass `--location ""` to clear the configured city.
Both modes respect the remote filter and skip previously seen jobs. These options
are CLI-only. The daily schedule and default provider stay the same.

### 1. Search — JobSpy (daily) + JSearch (every 2 days)

**JobSpy** hits LinkedIn's undocumented public guest API — no login, no API key, returns full job descriptions (~60 results/run).

**JSearch** queries Google Jobs via RapidAPI, aggregating postings from LinkedIn, Indeed, Dice, Remotive, and 100+ company career pages (~100 results/run).

The scheduler uses a state file (`~/.job-hunter-jsearch-last-run`) to decide whether JSearch runs. If both run, their outputs are merged and deduplicated:

```
JobSpy  ~60 jobs ─┐
                  ├─ deduplicate → ~130–160 unique jobs
JSearch ~100 jobs─┘
```

Each site is scraped independently with automatic retry, so one board failing (e.g. a LinkedIn rate limit) never wipes out results from the others.

### 2. Score against resume

Each job is scored 0–100 based on skill keyword matching:
- +5 per skill match (Python, SQL, machine learning, etc.)
- Bonus: role alignment (+15), healthcare domain (+10), EHR tools (+8), remote (+5)
- Skills are extracted automatically from your resume (PDF/DOCX/TXT)

### 2b. AI re-rank (interactive runs)

Keyword scoring is literal — it can't tell "we use Python for Excel macros" from "ML platform team". When you run `/job-hunt` interactively, Claude reads the top ~30 jobs plus your resume (`rerank.py prep`), judges each one holistically, and merges its 0–100 scores back (`rerank.py apply`). The tracker then sorts by AI score and adds a **Why** column. Cron runs skip this step and fall back to keyword scores — no API key or extra cost either way.

### 3. Save Job Tracker to Obsidian

Writes `Job Tracker - YYYY-MM-DD.md` with all jobs scoring above `min_score` (default **70**), sorted by score descending. Idempotent — skips if today's file already exists.

```markdown
| # | Score | Title | Company | Salary | Remote | Source | Why | Link |
|---|-------|-------|---------|--------|--------|--------|-----|------|
| 1 | 92    | Data Engineer II | Dana-Farber Cancer Institute | - | Yes | Indeed | Strong healthcare + Python overlap | [Apply](url) |
| 2 | 88    | Senior Health Data Informaticist | Veeva Systems | - | Yes | Linkedin | EHR domain match, senior fit | [Apply](url) |
```

### 4. Wait for User Selection — STOP HERE

After saving the tracker:

> "Saved X jobs to **Job Tracker - YYYY-MM-DD.md** in Obsidian. Review the file and tell me which numbers you'd like cover letters for (e.g. '1, 3')."

**Never auto-generate cover letters. Always wait for user to select.**

### 5. Generate Cover Letters

```bash
~/.venv/job-hunter/bin/python3 ~/.claude/skills/job-hunter/scripts/generate_cover_letters.py \
  --jobs /path/to/scored_jobs.json \
  --indices "1,3"
```

Saves to `Cover Letters/YYYY-MM-DD/Company - Title.md` in your Obsidian vault.

## Configuration Reference

Config file: `~/.config/job-hunter/config.json`

```json
{
  "jsearch_api_key": "your-rapidapi-key",
  "search_provider": "jobspy",
  "resume_path": "/path/to/resume.pdf",
  "obsidian_vault": "~/Documents/Obsidian Vault/job-hunter",
  "user_name": "Your Name",
  "min_score": 70,
  "search": {
    "keywords": ["data analyst", "healthcare data analyst", "research analyst"],
    "location": "Boston, MA",
    "remote": true,
    "time_range": "week",
    "max_results_per_query": 20,
    "job_domains": ["linkedin.com", "indeed.com"],
    "linkedin_fetch_description": true,
    "request_delay": 3,
    "proxies": [],
    "user_agent": "",
    "country_indeed": "USA"
  }
}
```

### Key Fields

| Field | Description |
|-------|-------------|
| `jsearch_api_key` | RapidAPI key for JSearch (free tier: 200 req/month) |
| `search_provider` | `"jobspy"` (default) or `"jsearch"` for manual override |
| `min_score` | Tracker only includes jobs scoring above this (default 70) |
| `search.max_results_per_query` | Max 20 for JobSpy, max 10 for JSearch |
| `search.job_domains` | Used by JobSpy; maps to `linkedin`, `indeed`, `glassdoor`, `zip_recruiter`. Glassdoor is off by default (upstream 400 errors) |
| `search.linkedin_fetch_description` | Full LinkedIn descriptions (1 extra request/job). Set `false` if you hit 429 rate limits |
| `search.request_delay` | Seconds between JobSpy calls (default 3) — reduces rate-limiting |
| `search.proxies` | Proxy list `["user:pass@host:port"]` — the reliable fix for persistent LinkedIn 429s |
| `search.user_agent` | Override JobSpy's default browser user-agent if it gets blocked |
| `search.country_indeed` | Indeed/Glassdoor country (default `"USA"`) |

## Scheduling

Set up a daily cron to run the full pipeline automatically:

```bash
# Run job hunt daily at 10am
0 10 * * * bash ~/.claude/skills/job-hunter/scripts/daily_job_hunt.sh
```

The script decides internally whether to also run JSearch (every 2 days). To force a JSearch run:

```bash
rm ~/.job-hunter-jsearch-last-run
```

## API Usage & Cost

| Provider | Free Tier | Usage per run | Monthly (daily cron) |
|----------|-----------|---------------|----------------------|
| JobSpy | Unlimited | 0 requests | $0 |
| JSearch | 200 req/month | 7–14 requests | ~98 req/month ✓ |

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/jobspy_scraper.py` | LinkedIn/Indeed via guest API (no key) |
| `scripts/jsearch_scraper.py` | Google Jobs via RapidAPI |
| `scripts/thejobsapi_scraper.py` | Manual US job search with The Jobs API |
| `scripts/run_search.py` | Provider-switching search CLI |
| `scripts/score_jobs.py` | Score jobs against resume (keyword-based) |
| `scripts/rerank.py` | Prep/apply AI re-ranking by Claude (interactive runs) |
| `scripts/write_tracker.py` | Write ranked Job Tracker markdown to Obsidian |
| `scripts/generate_cover_letters.py` | Generate cover letter templates |
| `scripts/daily_job_hunt.sh` | Full pipeline orchestration (cron) |
| `scripts/setup_config.py` | Interactive config setup |
| `scripts/setup_venv.sh` | Virtual environment setup |
| `scripts/common/` | Shared modules (config, scoring, dedup) |

## Obsidian Structure

```
job-hunter/
├── Job Tracker - 2026-02-28.md   # Today's tracker
├── Job Tracker - 2026-02-27.md   # Yesterday's tracker
├── Cover Letters/
│   ├── 2026-02-28/
│   │   ├── Dana-Farber - Data Engineer II.md
│   │   └── Veeva Systems - Senior Health Data Informaticist.md
│   └── 2026-02-27/
```

## Troubleshooting

**No jobs found**
- Check `~/.job-hunter.log` — runs print per-site totals (`Per-site totals: linkedin=0, indeed=25`) so you can see which board failed
- Broaden search keywords in config

**LinkedIn returns 0 results / 429 errors**
- LinkedIn aggressively rate-limits (~100 results per IP, then blocks). In config:
  1. Set `search.linkedin_fetch_description: false` (biggest win — cuts requests by ~95%)
  2. Lower `search.max_results_per_query`
  3. Increase `search.request_delay` (e.g. 10)
  4. Add `search.proxies` — per JobSpy maintainers, proxies are the only durable fix
- Indeed has no rate limiting and full descriptions — results still flow while LinkedIn cools down

**JSearch API errors**
- Verify key at [rapidapi.com](https://rapidapi.com)
- Check monthly usage (200 free requests)
- Delete `~/.job-hunter-jsearch-last-run` to retry

**Glassdoor 400 errors in logs**
- Known upstream issue in JobSpy — Glassdoor is excluded from default sites; remove `glassdoor.com` from `job_domains` if you added it

**Virtual environment issues**
- Re-run `bash ~/.claude/skills/job-hunter/scripts/setup_venv.sh`
- Requires Python 3.10+

## Acknowledgments

- **[JobSpy](https://github.com/speedyapply/JobSpy)** — Job scraping library that powers the LinkedIn and Indeed integration. Thanks to the JobSpy team for making job data accessible without API keys.
