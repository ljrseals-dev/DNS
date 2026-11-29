"""Offline tests: the Brute Genius client is mocked, nothing touches the network."""
from __future__ import annotations

import os
import sys

os.environ.update(
    ADMIN_TOKEN="t",
    DNS_API_BASE_URL="http://x",
    DNS_API_TOKEN="t",
    BRUTE_GENIUS_URL="http://127.0.0.1:8000",
)
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi.testclient import TestClient  # noqa: E402

import admin_main  # noqa: E402
from brute_genius_mcp import HARD_MAX_COST_USD  # noqa: E402

H = {"X-Admin-Token": "t"}


class FakeBG:
    def __init__(self, plan):
        self._plan, self.calls = plan, []

    def xpu_probe(self):
        self.calls.append("probe")
        return {"xpus": []}

    def plan(self, **kw):
        self.calls.append("plan")
        self.last = kw
        return self._plan

    def kill(self, plan_id):
        self.calls.append("kill")
        return {"killed": plan_id}


def client(plan):
    fake = FakeBG(plan)
    admin_main._bg = fake
    return TestClient(admin_main.app), fake


def test_health_open():
    c, _ = client({})
    assert c.get("/health").status_code == 200


def test_auth_required():
    c, _ = client({})
    assert c.post("/admin/brute/plan", json={}).status_code == 422  # header missing
    assert c.post("/admin/brute/plan", json={}, headers={"X-Admin-Token": "bad"}).status_code == 401


def test_probe_runs_before_plan():
    c, fake = client({"plan_id": "p1", "estimated_cost_usd": 2.0})
    r = c.post("/admin/brute/plan", json={}, headers=H)
    assert r.status_code == 200
    assert fake.calls[:2] == ["probe", "plan"]


def test_over_ceiling_returns_402_with_estimate():
    c, _ = client({"plan_id": "p2", "estimated_cost_usd": 55.0})
    r = c.post("/admin/brute/plan", json={}, headers=H)
    assert r.status_code == 402
    assert r.json()["detail"]["estimated_cost_usd"] == 55.0


def test_pydantic_rejects_ceiling_above_10():
    c, _ = client({"plan_id": "p3"})
    r = c.post("/admin/brute/plan", json={"max_cost_usd": 999}, headers=H)
    assert r.status_code == 422


def test_kill_calls_tool():
    c, fake = client({})
    r = c.post("/admin/brute/kill", json={"plan_id": "p1"}, headers=H)
    assert r.status_code == 200 and "kill" in fake.calls


def test_ceiling_constant():
    assert HARD_MAX_COST_USD == 10.00
