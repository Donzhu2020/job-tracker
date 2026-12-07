"""Contracts that used to be prose in CLAUDE.md / SKILL.md, now executable."""

import json
import math

import pytest

from common.dedup import deduplicate_jobs, generate_job_id, load_seen_jobs
from common.job_scoring import score_job, score_jobs
from common.schema import RAW_JOB_KEYS
from conftest import make_job

# ---- schema: both providers emit exactly the same keys -------------------


def test_jobspy_normalizer_emits_schema():
    from jobspy_scraper import normalize_jobspy_row

    job = normalize_jobspy_row({"job_url": "https://x/1", "title": "DA", "company": "C",
                                "is_remote": math.nan, "site": "linkedin"})
    assert set(job) == RAW_JOB_KEYS
    assert job["remote"] is False  # NaN from pandas must not read as remote


def test_jsearch_normalizer_emits_schema():
    from jsearch_scraper import normalize_jsearch_result

    job = normalize_jsearch_result({"job_title": "DA", "employer_name": "C",
                                    "job_apply_link": "https://x/2", "job_publisher": "Indeed"})
    assert set(job) == RAW_JOB_KEYS
    assert job["source"] == "indeed"


def test_job_id_is_12_hex_with_fallback_key():
    with_url = generate_job_id({"url": "https://x/1"})
    without = generate_job_id({"title": "A", "company": "B", "location": "C"})
    assert len(with_url) == len(without) == 12
    assert with_url != without
    assert generate_job_id({"url": "  https://x/1 "}) == with_url


# ---- dedup ---------------------------------------------------------------


def test_dedup_by_url_but_empty_urls_never_merge():
    a = make_job(url="https://x/1", title="A")
    b = make_job(url="https://x/1", title="B", company="Other")
    c = make_job(url="", title="C", company="C1")
    d = make_job(url="", title="D", company="D1")
    out = deduplicate_jobs([a, b, c, d])
    assert len(out) == 3


def test_dedup_key_is_title_and_company_not_title_alone():
    same_title = [make_job(url=f"https://x/{i}", company=co) for i, co in enumerate(["A", "B"])]
    assert len(deduplicate_jobs(same_title)) == 2


def test_dedup_prefers_better_source():
    ind = make_job(url="https://indeed/1", source="indeed")
    li = make_job(url="https://linkedin/1", source="linkedin", title="data analyst!")
    assert deduplicate_jobs([ind, li])[0]["source"] == "linkedin"


def test_seen_jobs_read_from_dated_and_legacy_trackers(tmp_path):
    (tmp_path / "Job Tracker - 2026-02-27.md").write_text("| 1 | 80 | t | c | - | No | L | [Apply](https://x/1) |\n")
    (tmp_path / "Job Tracker.md").write_text("| 1 | 80 | t | c | - | No | L | [Apply](https://x/2) |\n")
    seen = load_seen_jobs(str(tmp_path))
    assert generate_job_id({"url": "https://x/1"}) in seen
    assert generate_job_id({"url": "https://x/2"}) in seen


# ---- scoring (characterization: the code is the spec) ---------------------


def test_scoring_examples():
    skills = ["python", "sql"]
    plain = score_job({"title": "Barista", "description": "", "company": ""}, skills)
    assert plain == (0, "General fit")
    # 2 skills * 5 + data analyst 15 + healthcare 10 + EHR 10 + remote 5
    s, reason = score_job({"title": "Data Analyst", "company": "Hosp",
                           "description": "python sql healthcare epic remote"}, skills)
    assert s == 50 and reason == "Matches: python, sql"


def test_scores_capped_at_100_and_sorted_desc():
    jobs = [make_job(title="x", description=""),
            make_job(url="u2", title="data scientist research analyst health informatics",
                     description="python sql healthcare ehr research phd wearable remote")]
    out = score_jobs(jobs, resume_skills=["python", "sql"])
    assert [j["match_score"] for j in out] == sorted((j["match_score"] for j in out), reverse=True)
    assert out[0]["match_score"] <= 100


def test_docx_resume_is_read(tmp_path):
    from docx import Document

    from common.job_scoring import extract_skills_from_resume, load_resume_text

    p = tmp_path / "r.docx"
    d = Document()
    d.add_paragraph("Python and PyTorch for healthcare")
    d.save(p)
    assert {"python", "pytorch", "healthcare"} <= set(extract_skills_from_resume(load_resume_text(str(p))))


# ---- rerank apply validation ------------------------------------------------


@pytest.fixture
def scored(tmp_path):
    jobs = [make_job(url=f"https://x/{i}", title=f"T{i}", match_score=90 - i) for i in range(4)]
    p = tmp_path / "scored.json"
    p.write_text(json.dumps(jobs))
    return p, jobs


def _apply(argv, monkeypatch):
    import rerank

    monkeypatch.setattr("sys.argv", ["rerank.py", "apply", *argv])
    rerank.main()


def test_rerank_rejects_missing_unknown_and_bad_values(scored, tmp_path, monkeypatch, capsys):
    path, jobs = scored
    bad = {jobs[0]["id"]: {"ai_score": 101, "ai_reason": "x" * 81},
           "nope": {"ai_score": 50, "ai_reason": "ok"},
           jobs[1]["id"]: {"ai_score": 5.5, "ai_reason": "ok"}}
    r = tmp_path / "r.json"
    r.write_text(json.dumps(bad))
    with pytest.raises(SystemExit) as e:
        _apply(["-i", str(path), "-r", str(r), "--top", "3"], monkeypatch)
    assert e.value.code == 2
    err = capsys.readouterr().err
    for needle in ("have no score", "unknown job id", "0-100", "max 80"):
        assert needle in err
    assert json.loads(path.read_text()) == jobs  # input untouched on rejection


def test_rerank_apply_sets_final_score_and_resorts(scored, tmp_path, monkeypatch):
    path, jobs = scored
    good = {j["id"]: {"ai_score": 10 * (i + 1), "ai_reason": "fit"} for i, j in enumerate(jobs[:3])}
    r = tmp_path / "r.json"
    r.write_text(json.dumps(good))
    _apply(["-i", str(path), "-r", str(r), "--top", "3"], monkeypatch)
    out = json.loads(path.read_text())
    assert [j["final_score"] for j in out] == sorted((j["final_score"] for j in out), reverse=True)
    unscored = next(j for j in out if j["id"] == jobs[3]["id"])
    assert unscored["final_score"] == unscored["match_score"] and "ai_score" not in unscored
