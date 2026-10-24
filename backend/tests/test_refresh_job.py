"""The internal scheduled-job entry point shares the manual pipeline and signals outcome via exit codes."""

import json

import pytest

from app.db.enums import RefreshTrigger
from app.db.repositories import refresh_runs as runs_repo
from app.db.session import Database
from app.jobs import refresh as job
from tests.support import T0, FakeWeb, make_service

SECRET = "pw-must-not-appear"


@pytest.fixture
def web() -> FakeWeb:
    return FakeWeb()


@pytest.fixture
def wired(database, web, monkeypatch):
    monkeypatch.setattr(Database, "from_settings", classmethod(lambda cls, settings: database))
    monkeypatch.setattr(job, "build_service", lambda db: make_service(db, web))
    return database


async def test_success_exits_0_and_prints_a_safe_json_summary(wired, capsys):
    code = await job.run_job(RefreshTrigger.SCHEDULED, None)
    out = capsys.readouterr().out
    summary = json.loads(out)
    assert code == 0
    assert summary["status"] == "success" and summary["trigger_type"] == "scheduled" and summary["items_new"] == 30
    assert {s["source_slug"] for s in summary["sources"]} == {"f1-news-rss", "jolpica-f1"}
    assert "postgres" not in out.lower()


async def test_partial_failure_exits_2(wired, web, capsys):
    web.feed_status = 503
    assert await job.run_job(RefreshTrigger.SCHEDULED, None) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "partial_success"


async def test_total_failure_exits_1(wired, web, capsys):
    web.feed_status = 503
    web.jolpica.fail["schedule"] = 503
    assert await job.run_job(RefreshTrigger.SCHEDULED, None) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "failed"


async def test_skips_with_exit_3_when_a_refresh_is_already_running(wired, capsys):
    async with wired.session_scope() as session:
        await runs_repo.start_run(session, RefreshTrigger.MANUAL, started_at=T0)  # service clock starts at T0
    assert await job.run_job(RefreshTrigger.SCHEDULED, None) == 3
    assert "already running" in capsys.readouterr().err


async def test_source_filter_and_unknown_source(wired, web, capsys):
    assert await job.run_job(RefreshTrigger.SCHEDULED, ["jolpica-f1"]) == 0
    assert [s["source_slug"] for s in json.loads(capsys.readouterr().out)["sources"]] == ["jolpica-f1"]
    assert await job.run_job(RefreshTrigger.SCHEDULED, ["nope"]) == 1
    assert "unknown source" in capsys.readouterr().err


async def test_missing_database_url_fails_clearly(monkeypatch, capsys):
    monkeypatch.setattr(Database, "from_settings", classmethod(lambda cls, settings: None))
    assert await job.run_job(RefreshTrigger.SCHEDULED, None) == 1
    assert "DATABASE_URL is not set" in capsys.readouterr().err


def test_cli_argument_parsing_rejects_bad_triggers():
    with pytest.raises(SystemExit):
        job.main(["--trigger", "whenever"])
