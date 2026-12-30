"""An MCP server that lets an AI assistant manage a job-application tracker in a local JSON file."""
import json
import os
import tempfile
import threading
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

Status = Literal["applied", "interview", "offer", "rejected", "withdrawn"]

mcp = MCPServer("jobs-tracker", instructions="Tracks the user's job applications. Dates are YYYY-MM-DD.")

# ponytail: this lock covers one server process. Two assistants writing at the same moment
# could lose an update; move to SQLite if that ever matters.
lock = threading.Lock()


# --- Storage: one JSON file -------------------------------------------------

def data_file() -> Path:
    return Path(os.environ.get("JOBS_TRACKER_FILE", "~/.jobs-tracker.json")).expanduser()


def load() -> list[dict[str, Any]]:
    path = data_file()
    if not path.exists():
        return []
    try:
        applications = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(applications, list):
            raise ValueError
    except ValueError:  # includes invalid JSON
        # Stop here. Carrying on would overwrite a file the user may be able to repair.
        raise ToolError(f"{path.name} is not a valid tracker file. Fix or move it, then try again.")
    return applications


def save(applications: list[dict[str, Any]]) -> None:
    """Write a temporary file, then swap it in, so a crash cannot leave half a file."""
    path = data_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(applications, file, indent=2, ensure_ascii=False)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def today() -> date:
    return date.today()


# --- Tools: the docstring and type hints are what the assistant sees ---------

@mcp.tool()
def add_application(company: str, role: str, applied_on: date | None = None, notes: str = "") -> dict[str, Any]:
    """Add a job application. applied_on defaults to today. New applications start as "applied"."""
    company, role = company.strip(), role.strip()
    if not company or not role:
        raise ToolError("Both company and role are needed.")
    applied = applied_on or today()
    if applied > today():
        raise ToolError("applied_on cannot be in the future.")
    with lock:
        applications = load()
        for existing in applications:
            if (existing["company"].casefold(), existing["role"].casefold()) == (company.casefold(), role.casefold()):
                raise ToolError(f"Already tracked as #{existing['id']}. Use update_status to change it.")
        application = {
            "id": max((a["id"] for a in applications), default=0) + 1,
            "company": company,
            "role": role,
            "status": "applied",
            "applied_on": applied.isoformat(),
            "notes": notes,
            "history": [{"status": "applied", "on": applied.isoformat()}],
        }
        save([*applications, application])
    return application


@mcp.tool()
def update_status(application_id: int, status: Status) -> dict[str, Any]:
    """Move an application to a new status. Use list_applications first to find its id."""
    with lock:
        applications = load()
        application = next((a for a in applications if a["id"] == application_id), None)
        if application is None:
            raise ToolError(f"There is no application #{application_id}.")
        if application["status"] != status:
            application["status"] = status
            application["history"].append({"status": status, "on": today().isoformat()})
            save(applications)
    return application


@mcp.tool()
def list_applications(status: Status | None = None, applied_from: date | None = None,
                      applied_to: date | None = None) -> list[dict[str, Any]]:
    """List applications, newest first. Filter by status and by applied date (both ends included)."""
    # ISO dates sort correctly as text, so they can be compared as strings.
    start = applied_from.isoformat() if applied_from else ""
    end = applied_to.isoformat() if applied_to else "9999"
    found = [a for a in load() if status in (None, a["status"]) and start <= a["applied_on"] <= end]
    return sorted(found, key=lambda a: (a["applied_on"], a["id"]), reverse=True)


@mcp.tool()
def weekly_summary(week_of: date | None = None) -> dict[str, Any]:
    """Summarise one Monday-to-Sunday week: new applications, status changes and totals. Defaults to this week."""
    day = week_of or today()
    monday = day - timedelta(days=day.weekday())
    start, end = monday.isoformat(), (monday + timedelta(days=6)).isoformat()
    applications = load()
    totals: dict[str, int] = {}
    for application in applications:
        totals[application["status"]] = totals.get(application["status"], 0) + 1
    return {
        "week": f"{start} to {end}",
        "new_applications": [f"{a['company']}: {a['role']}" for a in applications if start <= a["applied_on"] <= end],
        "status_changes": [
            f"{a['company']}: {before['status']} -> {after['status']} on {after['on']}"
            for a in applications
            for before, after in zip(a["history"], a["history"][1:])
            if start <= after["on"] <= end
        ],
        "totals_now": totals,
    }


def main() -> None:
    mcp.run()  # stdio: the assistant starts this program and talks to it over stdin and stdout


if __name__ == "__main__":
    main()
