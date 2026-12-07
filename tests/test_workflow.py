"""Workflow guarantees: idempotent tracker, cover letters only on explicit selection,
config schema, and the cron pipeline end-to-end (offline, fake JobSpy)."""

import json
import os
import subprocess
import sys
import textwrap
from datetime import date

import pytest

from common.config import check_config
from common.paths import tracker_snapshot_path
from conftest import REPO, SCRIPTS, make_job

TODAY = date.today().isoformat()


def run(script, *args, env=None):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, env=env or os.environ.copy())


def _scored(home, n=5):
    jobs = [make_job(url=f"https://x/{i}", title=f"Role {i}", company=f"Co{i}",
                     match_score=95 - 10 * i) for i in range(n)]
    p = home / "scored.json"
    p.write_text(json.dumps(jobs))
    return p, jobs


# ---- tracker ---------------------------------------------------------------


def test_tracker_filters_strictly_above_min_and_is_idempotent(home, config_file):
    path, _ = _scored(home)
    first = run("write_tracker.py", "-i", str(path), "--config", str(config_file))
    assert first.returncode == 0, first.stderr
    tracker = home / "vault" / f"Job Tracker - {TODAY}.md"
    body = tracker.read_text()
    assert "Role 2" in body and "Role 3" not in body  # 75 > 70, 65 is not
    tracker.write_text("user edits")
    second = run("write_tracker.py", "-i", str(path), "--config", str(config_file))
    assert "skipping" in second.stdout and tracker.read_text() == "user edits"
    forced = run("write_tracker.py", "-i", str(path), "--config", str(config_file), "--force")
    assert forced.returncode == 0 and "Role 0" in tracker.read_text()


def test_tracker_rows_align_with_snapshot(home, config_file):
    path, _ = _scored(home)
    run("write_tracker.py", "-i", str(path), "--config", str(config_file))
    rows = json.loads(tracker_snapshot_path(TODAY).read_text())
    lines = [ln for ln in (home / "vault" / f"Job Tracker - {TODAY}.md").read_text().splitlines()
             if ln.startswith("| ") and ln[2].isdigit()]
    assert len(lines) == len(rows)
    for ln, job in zip(lines, rows, strict=True):
        assert job["title"] in ln and job["url"] in ln


# ---- cover letters ---------------------------------------------------------


def test_cover_letters_require_explicit_indices(home, config_file):
    r = run("generate_cover_letters.py", "--config", str(config_file))
    assert r.returncode != 0 and "--indices" in r.stderr
    assert not (home / "vault" / "Cover Letters").exists()


def test_cover_letters_use_tracker_rows(home, config_file):
    path, _ = _scored(home)
    run("write_tracker.py", "-i", str(path), "--config", str(config_file))
    r = run("generate_cover_letters.py", "--indices", "2", "--config", str(config_file))
    assert r.returncode == 0, r.stderr
    files = list((home / "vault" / "Cover Letters" / TODAY).iterdir())
    assert [f.name for f in files] == ["Co1 - Role 1.md"]
    bad = run("generate_cover_letters.py", "--indices", "9", "--config", str(config_file))
    assert bad.returncode == 2 and "out of range" in bad.stderr


# ---- config schema -----------------------------------------------------------


@pytest.mark.parametrize("cfg, needle", [
    ({"search_provider": "tavily"}, "one of"),
    ({"min_score": "70"}, "must be int"),
    ({"min_score": 170}, "0-100"),
    ({"search": {"time_range": "fortnight"}}, "one of"),
    ({"search": {"remote": "yes"}}, "must be bool"),
    ({"search": {"max_results_per_query": 0}}, ">= 1"),
])
def test_config_errors(cfg, needle):
    errors, _ = check_config(cfg)
    assert any(needle in e for e in errors), errors


def test_config_unknown_key_warns_and_default_config_is_valid():
    from setup_config import DEFAULT_CONFIG

    from common.config import SEARCH_SCHEMA, TOP_LEVEL_SCHEMA

    assert check_config(DEFAULT_CONFIG) == ([], [])
    # every schema key ships in the default config (and vice versa, via the line above)
    assert set(TOP_LEVEL_SCHEMA) == set(DEFAULT_CONFIG)
    assert set(SEARCH_SCHEMA) == set(DEFAULT_CONFIG["search"])
    _, warnings = check_config({"search_provder": "jobspy"})
    assert warnings and "typo" in warnings[0]


# ---- cron pipeline end-to-end -------------------------------------------------

FAKE_JOBSPY = textwrap.dedent('''
    import pandas as pd
    def scrape_jobs(site_name, search_term, **kw):
        site = site_name[0]
        return pd.DataFrame([{
            "site": site, "job_url": f"https://{site}/{search_term}/{i}",
            "title": f"Data Analyst {i}", "company": f"Hospital {i}", "location": "Boston, MA",
            "description": "python sql healthcare epic research phd", "is_remote": False,
        } for i in range(3)])
''')


def test_cron_pipeline_writes_tracker_and_never_cover_letters(home, config_file):
    fake = home / "fakemods"
    fake.mkdir()
    (fake / "jobspy.py").write_text(FAKE_JOBSPY)
    cfg_dir = home / ".config" / "job-hunter"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "config.json").write_text(config_file.read_text())
    env = {**os.environ, "PYTHON": sys.executable, "PYTHONPATH": str(fake)}
    r = subprocess.run(["bash", str(SCRIPTS / "daily_job_hunt.sh")], capture_output=True,
                       text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    vault = home / "vault"
    assert (vault / f"Job Tracker - {TODAY}.md").exists()
    assert tracker_snapshot_path(TODAY).exists()
    assert not (vault / "Cover Letters").exists()
    assert "generate_cover_letters" not in (SCRIPTS / "daily_job_hunt.sh").read_text()


def test_setup_venv_uses_repo_requirements():
    text = (SCRIPTS / "setup_venv.sh").read_text()
    assert ".claude/skills" not in text and "requirements.txt" in text
    assert (REPO / "requirements.txt").exists()
