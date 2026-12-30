"""Call the tools the way an assistant does: through an MCP client, against a temporary file."""
import asyncio
import json
from datetime import date

import pytest
from mcp import Client

import jobs_tracker_mcp as server


@pytest.fixture(autouse=True)
def tracker(tmp_path, monkeypatch):
    path = tmp_path / "applications.json"
    monkeypatch.setenv("JOBS_TRACKER_FILE", str(path))
    monkeypatch.setattr(server, "today", lambda: date(2026, 12, 16))  # a Wednesday
    return path


def call(tool, **arguments):
    async def go():
        async with Client(server.mcp) as client:
            return await client.call_tool(tool, arguments)
    return asyncio.run(go())


def ok(tool, **arguments):
    result = call(tool, **arguments)
    assert not result.is_error, result.content
    data = result.structured_content
    return data["result"] if set(data) == {"result"} else data


def error(tool, **arguments):
    result = call(tool, **arguments)
    assert result.is_error
    return result.content[0].text


def test_the_four_tools_are_offered():
    async def go():
        async with Client(server.mcp) as client:
            return {t.name for t in (await client.list_tools()).tools}
    assert asyncio.run(go()) == {"add_application", "update_status", "list_applications", "weekly_summary"}


def test_add_saves_to_the_file(tracker):
    added = ok("add_application", company=" Bluefinch ", role="TPM")
    assert (added["id"], added["company"], added["applied_on"]) == (1, "Bluefinch", "2026-12-16")
    assert json.loads(tracker.read_text()) == [added]


def test_add_rejects_bad_input(tracker):
    ok("add_application", company="Bluefinch", role="TPM")
    assert "Already tracked as #1" in error("add_application", company="bluefinch", role="tpm")
    assert "needed" in error("add_application", company=" ", role="TPM")
    assert "future" in error("add_application", company="Marlow", role="TPM", applied_on="2027-01-01")
    error("add_application", company="Marlow", role="TPM", applied_on="last week")
    assert len(json.loads(tracker.read_text())) == 1


def test_update_keeps_history_and_ignores_repeats():
    ok("add_application", company="Bluefinch", role="TPM", applied_on="2026-12-01")
    ok("update_status", application_id=1, status="interview")
    updated = ok("update_status", application_id=1, status="interview")
    assert updated["history"] == [{"status": "applied", "on": "2026-12-01"}, {"status": "interview", "on": "2026-12-16"}]
    assert "no application #9" in error("update_status", application_id=9, status="offer")
    error("update_status", application_id=1, status="ghosted")


def test_list_filters_by_status_and_date():
    for company, day in [("A", "2026-11-30"), ("B", "2026-12-01"), ("C", "2026-12-10")]:
        ok("add_application", company=company, role="PM", applied_on=day)
    ok("update_status", application_id=3, status="rejected")
    names = lambda **f: [a["company"] for a in ok("list_applications", **f)]
    assert names() == ["C", "B", "A"]
    assert names(status="applied") == ["B", "A"]
    assert names(applied_from="2026-12-01", applied_to="2026-12-10") == ["C", "B"]
    assert names(status="applied", applied_from="2026-12-01") == ["B"]


def test_weekly_summary_runs_monday_to_sunday():
    ok("add_application", company="Sunday before", role="PM", applied_on="2026-12-13")
    ok("add_application", company="Monday", role="PM", applied_on="2026-12-14")
    ok("update_status", application_id=1, status="interview")
    summary = ok("weekly_summary")
    assert summary["week"] == "2026-12-14 to 2026-12-20"
    assert summary["new_applications"] == ["Monday: PM"]
    assert summary["status_changes"] == ["Sunday before: applied -> interview on 2026-12-16"]
    assert summary["totals_now"] == {"interview": 1, "applied": 1}
    assert ok("weekly_summary", week_of="2026-12-13")["new_applications"] == ["Sunday before: PM"]


def test_a_broken_file_is_reported_and_left_alone(tracker):
    tracker.write_text("{broken")
    assert "not a valid tracker file" in error("add_application", company="A", role="PM")
    assert tracker.read_text() == "{broken"
