# jobs-tracker-mcp

A small MCP server that lets an AI assistant manage your job applications, stored in one JSON file on your computer.

## What is MCP?

MCP (Model Context Protocol) is an open standard that lets AI assistants use outside tools and data. You write a server once, and any assistant that supports MCP can use it.

## Demo

![An assistant adding, updating, listing and summarising applications](docs/demo.gif)

This is a replay of four real requests to Claude. The wording, tool calls and answers are unedited; only the timing is not real. The applications are made up.

## Tools

| Tool | What it does |
|---|---|
| `add_application` | Adds a company and role. The date defaults to today. Duplicates are refused. |
| `update_status` | Moves an application to `applied`, `interview`, `offer`, `rejected` or `withdrawn`, and keeps the history. |
| `list_applications` | Lists applications, filtered by status and applied date. |
| `weekly_summary` | Shows new applications, status changes and totals for a Monday-to-Sunday week. |

## Set it up

You need [uv](https://docs.astral.sh/uv/) and git.

**Claude Code**

```bash
claude mcp add jobs-tracker -- uvx --from git+https://github.com/sssrujangowda/jobs-tracker-mcp jobs-tracker-mcp
```

**Claude Desktop**: open Settings > Developer > Edit Config, add this, then restart the app.

```json
{
  "mcpServers": {
    "jobs-tracker": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/sssrujangowda/jobs-tracker-mcp", "jobs-tracker-mcp"]
    }
  }
}
```

If Claude Desktop cannot find `uvx`, use its full path (`which uvx` shows it).

Then try: "I applied to Bluefinch Payments for Technical Program Manager today. Add it."

Tested with Claude Code; Claude Desktop config not yet tested.

## Your data

Applications are saved in `.jobs-tracker.json` in your home folder. Set the `JOBS_TRACKER_FILE` environment variable to use another file. The server makes no network calls, but the assistant you connect does see what the tools return.

If the file is damaged, the server reports it and leaves it alone. Use one assistant at a time: two writing at the same moment could lose an update.

## Design decisions

- **A JSON file, not a database.** One person's applications fit in a small file that you can open, read and back up. The cost is that only one assistant should write at a time.
- **Status history is kept.** Each change is added with its date, not written over the last one. The weekly summary depends on this.
- **Duplicates are refused.** Assistants sometimes repeat a request. The same company and role is not added twice; the assistant gets the existing entry's number to update.
- **A damaged file is never overwritten.** The server stops and says so, so you can repair it. Each save is written to a new file first and then swapped in, so a crash cannot leave half a file.

## Tests

```bash
uv run pytest
```

The tests call each tool through an MCP client, as an assistant would.
