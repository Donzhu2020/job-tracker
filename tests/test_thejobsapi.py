import httpx
import pytest
from thejobsapi_scraper import _salary, scrape_jobs

from common.schema import RAW_JOB_KEYS

JOB = {
    "title": "Engineer", "organization": "Example", "url": "https://example.org/jobs/7",
    "description_text": "Build software.", "locations": [{"label": "Austin, TX"}],
    "posted_at": "2026-01-01T12:00:00Z", "salary": {"min": 35, "currency": "USD", "period": "HOUR"},
}


def test_weekly_upper_bound():
    pay = {"currency": "USD", "period": "WEEK", "max": 1200}
    assert _salary({**pay, "min": 0}) == "USD up to 1200 / WEEK"
    assert _salary({**pay, "min": 900}) == "USD 900-1200 / WEEK"


@pytest.fixture
def requests(monkeypatch):
    sent = []

    def send(client, request, **kwargs):
        sent.append(request)
        if len(sent) == 1:
            return httpx.Response(200, json={"jobs": [], "next_cursor": "two"})
        return httpx.Response(200, json={"jobs": [None, JOB, JOB, {}]})

    monkeypatch.setattr(httpx.Client, "send", send)
    monkeypatch.setenv("THEJOBSAPI_KEY", "example")
    return sent


def test_demo_never_uses_a_key_and_returns_the_common_schema(requests):
    [job] = scrape_jobs({"search": {"location": "Boston, MA"}}, ["Engineer"], "", demo=True)
    assert set(job) == RAW_JOB_KEYS
    assert job["location"] == "Austin, TX" and job["salary"] == "USD 35 / HOUR"
    assert len(requests) == 2 and requests[1].url.params["cursor"] == "two"
    for request in requests:
        assert request.url.path == "/v1/demo/jobs" and "Authorization" not in request.headers
        assert "city" not in request.url.params and "window" not in request.url.params


def test_account_respects_seen_jobs_and_filters(requests, tmp_path):
    (tmp_path / "Job Tracker.md").write_text("| [Apply](https://example.org/jobs/7) |")
    config = {"obsidian_vault": str(tmp_path), "search": {"keywords": ["Engineer"], "remote": True}}
    assert scrape_jobs(config, location="Austin, TX", demo=False) == []
    first = requests[0]
    assert first.url.path == "/v1/jobs" and first.headers["Authorization"] == "Bearer example"
    assert first.url.params["remote"] == "true" and first.url.params["city"] == "Austin, TX"
    assert first.url.params["window"] == "7d" and "example" not in str(first.url)


def test_account_requires_a_key(requests, monkeypatch):
    monkeypatch.delenv("THEJOBSAPI_KEY")
    with pytest.raises(ValueError, match="THEJOBSAPI_KEY"):
        scrape_jobs({}, ["Engineer"], demo=False)
    assert not requests


@pytest.mark.parametrize("status", [401, 402, 403, 429, 503])
def test_errors_do_not_echo_responses_or_retry(monkeypatch, status):
    calls = []

    def send(client, request, **kwargs):
        calls.append(request)
        return httpx.Response(status, text="private")

    monkeypatch.setattr(httpx.Client, "send", send)
    monkeypatch.setenv("THEJOBSAPI_KEY", "example")
    with pytest.raises(RuntimeError) as error:
        scrape_jobs({}, ["Engineer"], demo=False)
    assert len(calls) == 1
    assert "private" not in str(error.value) and "example" not in str(error.value)


def test_timeout_hides_request_details(monkeypatch):
    def timeout(client, request, **kwargs):
        raise httpx.ReadTimeout("private")

    monkeypatch.setattr(httpx.Client, "send", timeout)
    with pytest.raises(RuntimeError, match="^The Jobs API request failed$"):
        scrape_jobs({}, ["Engineer"], demo=True)
