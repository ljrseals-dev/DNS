"""
A/B tests. Offline: the Brute Genius client is mocked, nothing touches the network.

- test_contract_*  run against BOTH builds: behaviour that must never differ.
- test_b_*         Build B hardening (these are the differences).
- test_a_*         characterisation of Build A's known gaps, so the A/B delta is on record.
"""
from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

from brute_genius_mcp import HARD_MAX_COST_USD

H = {"X-Admin-Token": "t"}


def load(build: str):
    return importlib.import_module(f"builds.build_{build.lower()}.app")


class FakeBG:
    def __init__(self, plan):
        self._plan, self.calls = plan, []

    def xpu_probe(self):
        self.calls.append("probe")
        return {"xpus": []}

    def plan(self, **kw):
        self.calls.append("plan")
        return self._plan

    def launch(self, plan_id, chip=None, nodes=None):
        self.calls.append("launch")
        return {"launched": plan_id}

    def kill(self, plan_id):
        self.calls.append("kill")
        return {"killed": plan_id}


def client(build: str, plan):
    mod = load(build)
    fake = FakeBG(plan)
    mod._bg = fake
    if hasattr(mod, "_approved_plans"):
        mod._approved_plans.clear()
    return TestClient(mod.app), fake


both = pytest.mark.parametrize("build", ["A", "B"])


# ---------------------------------------------------------------- contract (A and B)
@both
def test_contract_health_open_and_labelled(build):
    c, _ = client(build, {})
    r = c.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "build": build}


@both
def test_contract_auth(build):
    c, _ = client(build, {})
    assert c.post("/admin/brute/plan", json={}).status_code == 422
    assert c.post("/admin/brute/plan", json={}, headers={"X-Admin-Token": "bad"}).status_code == 401


@both
def test_contract_probe_before_plan(build):
    c, fake = client(build, {"plan_id": "p1", "estimated_cost_usd": 2.0})
    assert c.post("/admin/brute/plan", json={}, headers=H).status_code == 200
    assert fake.calls[:2] == ["probe", "plan"]


@both
def test_contract_402_over_ceiling(build):
    c, _ = client(build, {"plan_id": "p2", "estimated_cost_usd": 55.0})
    r = c.post("/admin/brute/plan", json={}, headers=H)
    assert r.status_code == 402 and r.json()["detail"]["estimated_cost_usd"] == 55.0


@both
def test_contract_422_above_ceiling(build):
    c, _ = client(build, {"plan_id": "p3"})
    assert c.post("/admin/brute/plan", json={"max_cost_usd": 999}, headers=H).status_code == 422


@both
def test_contract_kill_always_works(build):
    c, fake = client(build, {})
    assert c.post("/admin/brute/kill", json={"plan_id": "x"}, headers=H).status_code == 200
    assert "kill" in fake.calls


def test_ceiling_constant():
    assert HARD_MAX_COST_USD == 10.00


# ---------------------------------------------------------------- Build B hardening
def test_b_missing_estimate_fails_closed():
    c, _ = client("B", {"plan_id": "p4"})
    assert c.post("/admin/brute/plan", json={}, headers=H).status_code == 402


def test_b_missing_plan_id_fails_closed():
    c, _ = client("B", {"estimated_cost_usd": 1.0})
    assert c.post("/admin/brute/plan", json={}, headers=H).status_code == 402


def test_b_launch_rejects_unknown_plan():
    c, fake = client("B", {})
    r = c.post("/admin/brute/launch", json={"plan_id": "nope"}, headers=H)
    assert r.status_code == 409 and "launch" not in fake.calls


def test_b_launch_allows_approved_plan():
    c, fake = client("B", {"plan_id": "ok1", "estimated_cost_usd": 1.0})
    assert c.post("/admin/brute/plan", json={}, headers=H).status_code == 200
    assert c.post("/admin/brute/launch", json={"plan_id": "ok1"}, headers=H).status_code == 200
    assert "launch" in fake.calls


def test_b_refuses_to_start_without_token(monkeypatch):
    mod = load("B")
    monkeypatch.delenv("ADMIN_TOKEN")
    try:
        with pytest.raises(RuntimeError):
            importlib.reload(mod)
    finally:
        monkeypatch.setenv("ADMIN_TOKEN", "t")
        importlib.reload(mod)


# ---------------------------------------------------------------- Build A known gaps (characterisation)
def test_a_missing_estimate_passes_as_zero_dollars():
    c, _ = client("A", {"plan_id": "p5"})
    assert c.post("/admin/brute/plan", json={}, headers=H).status_code == 200  # the gap


def test_a_launch_accepts_unknown_plan():
    c, fake = client("A", {})
    assert c.post("/admin/brute/launch", json={"plan_id": "nope"}, headers=H).status_code == 200
    assert "launch" in fake.calls  # the gap
