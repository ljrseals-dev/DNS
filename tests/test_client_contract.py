"""Transport-selection contract for BruteGeniusClient."""
from __future__ import annotations

import pytest

from brute_genius_mcp import BruteGeniusClient, BruteGeniusError


def test_none_uses_env_url(monkeypatch):
    monkeypatch.setenv("BRUTE_GENIUS_URL", "http://127.0.0.1:8000/")
    assert BruteGeniusClient(base_url=None).base_url == "http://127.0.0.1:8000"


def test_empty_string_forces_stdio_despite_env(monkeypatch):
    monkeypatch.setenv("BRUTE_GENIUS_URL", "http://127.0.0.1:8000")
    c = BruteGeniusClient(base_url="", server_script="/nonexistent/server.py")
    assert c.base_url == "" and c._http is None
    with pytest.raises(BruteGeniusError, match="server.py not found"):
        c.call_tool("xpu_probe")  # routed to stdio, not HTTP


def test_no_transport_configured_raises(monkeypatch):
    monkeypatch.delenv("BRUTE_GENIUS_URL", raising=False)
    monkeypatch.delenv("BRUTE_GENIUS_SERVER_SCRIPT", raising=False)
    with pytest.raises(BruteGeniusError):
        BruteGeniusClient(base_url="")
