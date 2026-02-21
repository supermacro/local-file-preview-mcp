from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path
from typing import Optional

from fastmcp import FastMCP

mcp = FastMCP("local-web-preview")

# ---- Safety knobs (edit these) ----
# Only allow serving files from inside these folders:
ALLOWED_ROOTS = [
    Path.home() / "Projects",
    Path.home() / "Desktop",
]

# Only allow ports in this range:
PORT_MIN = 8000
PORT_MAX = 8999

# Bind to localhost only (not accessible on your LAN):
BIND_HOST = "127.0.0.1"

# Server process handle (persists while MCP server runs)
_server_proc: Optional[subprocess.Popen] = None
_server_port: Optional[int] = None
_server_dir: Optional[Path] = None


def _is_under_allowed_root(target: Path) -> bool:
    target = target.resolve()
    for root in ALLOWED_ROOTS:
        try:
            target.relative_to(root.resolve())
            return True
        except ValueError:
            continue
    return False


def _pick_free_port() -> int:
    # Find a free port in [PORT_MIN, PORT_MAX]
    for port in range(PORT_MIN, PORT_MAX + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((BIND_HOST, port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"No free port found in range {PORT_MIN}-{PORT_MAX}")


@mcp.tool
def start_preview(directory: str, file: str = "index.html", port: int = 0) -> str:
    """
    Start a localhost-only static file server for a folder and return the URL.

    directory: absolute path to folder containing your HTML
    file: default file to open (e.g., index.html)
    port: 0 to auto-pick, or specify a port in the allowed range
    """
    global _server_proc, _server_port, _server_dir

    dir_path = Path(directory).expanduser().resolve()

    if not dir_path.exists() or not dir_path.is_dir():
        raise ValueError(f"Not a directory: {dir_path}")

    if not _is_under_allowed_root(dir_path):
        raise PermissionError(
            "Directory not allowed. Add it to ALLOWED_ROOTS in server.py."
        )

    # Stop any existing server
    if _server_proc and _server_proc.poll() is None:
        _server_proc.terminate()
        _server_proc.wait(timeout=5)

    if port == 0:
        port = _pick_free_port()
    if not (PORT_MIN <= port <= PORT_MAX):
        raise ValueError(f"Port must be in range {PORT_MIN}-{PORT_MAX}")

    # Start python http.server serving only that directory, bound to localhost.
    # Use sys.executable so it uses this venv's python.
    cmd = [
        sys.executable,
        "-m",
        "http.server",
        str(port),
        "--bind",
        BIND_HOST,
        "--directory",
        str(dir_path),
    ]

    # Keep stdout quiet; errors go to stderr so logs show them.
    _server_proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ},
    )

    _server_port = port
    _server_dir = dir_path

    # Basic check: if it instantly exited, surface stderr.
    if _server_proc.poll() is not None:
        err = _server_proc.stderr.read() if _server_proc.stderr else ""
        raise RuntimeError(f"Server failed to start.\n{err}")

    return f"http://localhost:{port}/{file}"


@mcp.tool
def stop_preview() -> str:
    """Stop the currently running preview server (if any)."""
    global _server_proc, _server_port, _server_dir

    if not _server_proc or _server_proc.poll() is not None:
        _server_proc = None
        _server_port = None
        _server_dir = None
        return "No preview server was running."

    _server_proc.terminate()
    _server_proc.wait(timeout=5)

    _server_proc = None
    _server_port = None
    _server_dir = None
    return "Preview server stopped."


@mcp.tool
def preview_status() -> str:
    """Get current preview status."""
    if not _server_proc or _server_proc.poll() is not None:
        return "Preview server: stopped."
    return (
        f"Preview server: running at http://localhost:{_server_port}/ serving "
        f"{_server_dir}"
    )


if __name__ == "__main__":
    # STDIO transport is the default and what Claude Desktop expects.
    mcp.run()

