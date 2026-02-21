# MCP File Preview

FastMCP server that starts/stops a localhost-only static file preview server with directory and port safety checks.

## Requirements

- Python 3.12+
- `uv`

## Setup

```bash
uv sync
```

## Run MCP Server

```bash
uv run python -m file_preview_mcp.server
```

## Run Tests

```bash
uv run pytest
```
