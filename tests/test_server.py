from __future__ import annotations

from io import StringIO
from pathlib import Path

import pytest

from file_preview_mcp import server


class DummyProc:
    def __init__(self, poll_value=None, stderr_text: str = ""):
        self._poll_value = poll_value
        self.stderr = StringIO(stderr_text)
        self.terminated = False
        self.wait_called = False

    def poll(self):
        return self._poll_value

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=0):
        self.wait_called = True


@pytest.fixture(autouse=True)
def reset_state():
    server._server_proc = None
    server._server_port = None
    server._server_dir = None
    yield
    server._server_proc = None
    server._server_port = None
    server._server_dir = None


def test_is_under_allowed_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    inside = allowed / "inside"
    inside.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    monkeypatch.setattr(server, "ALLOWED_ROOTS", [allowed])

    assert server._is_under_allowed_root(inside) is True
    assert server._is_under_allowed_root(outside) is False


def test_start_preview_rejects_non_directory():
    with pytest.raises(ValueError, match="Not a directory"):
        server.start_preview("/definitely/missing/path")


def test_start_preview_rejects_disallowed_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    target = tmp_path / "site"
    target.mkdir()
    monkeypatch.setattr(server, "ALLOWED_ROOTS", [tmp_path / "other"])

    with pytest.raises(PermissionError, match="Directory not allowed"):
        server.start_preview(str(target))


def test_start_preview_rejects_out_of_range_port(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    site = tmp_path / "site"
    site.mkdir()
    monkeypatch.setattr(server, "ALLOWED_ROOTS", [tmp_path])

    with pytest.raises(ValueError, match="Port must be in range"):
        server.start_preview(str(site), port=99999)


def test_start_preview_returns_url_and_tracks_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    site = tmp_path / "site"
    site.mkdir()
    monkeypatch.setattr(server, "ALLOWED_ROOTS", [tmp_path])
    monkeypatch.setattr(server, "_pick_free_port", lambda: 8123)
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: DummyProc(None))

    url = server.start_preview(str(site), file="home.html", port=0)

    assert url == "http://localhost:8123/home.html"
    assert server._server_port == 8123
    assert server._server_dir == site.resolve()
    assert server._server_proc is not None


def test_start_preview_stops_existing_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    site = tmp_path / "site"
    site.mkdir()
    monkeypatch.setattr(server, "ALLOWED_ROOTS", [tmp_path])

    existing = DummyProc(None)
    server._server_proc = existing
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: DummyProc(None))

    server.start_preview(str(site), port=8001)

    assert existing.terminated is True
    assert existing.wait_called is True


def test_start_preview_surfaces_boot_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    site = tmp_path / "site"
    site.mkdir()
    monkeypatch.setattr(server, "ALLOWED_ROOTS", [tmp_path])
    monkeypatch.setattr(
        server.subprocess,
        "Popen",
        lambda *a, **k: DummyProc(poll_value=1, stderr_text="bind failed"),
    )

    with pytest.raises(RuntimeError, match="bind failed"):
        server.start_preview(str(site), port=8001)


def test_stop_preview_transitions_to_stopped():
    proc = DummyProc(None)
    server._server_proc = proc
    server._server_port = 8001
    server._server_dir = Path("/tmp/demo")

    msg = server.stop_preview()

    assert msg == "Preview server stopped."
    assert proc.terminated is True
    assert proc.wait_called is True
    assert server._server_proc is None
    assert server._server_port is None
    assert server._server_dir is None


def test_stop_preview_when_not_running():
    msg = server.stop_preview()
    assert msg == "No preview server was running."


def test_preview_status_states():
    assert server.preview_status() == "Preview server: stopped."

    server._server_proc = DummyProc(None)
    server._server_port = 8010
    server._server_dir = Path("/tmp/site")

    assert (
        server.preview_status()
        == "Preview server: running at http://localhost:8010/ serving /tmp/site"
    )

