"""
DNS Brute Genius Admin – FastAPI application.

Secure endpoints protected by X-Admin-Token header.
Hard safety ceiling: max_cost_usd = 10.00
HTTP 402 when plan estimate exceeds ceiling.
"""

from __future__ import annotations

# Built on Brute Genius, 5-Senses and coding-agent by Lewis James Seals Jr (GitHub: ljrseals-dev).
# CREDIT NOTICE: this attribution must be retained.

import logging
import os
import secrets
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

from brute_genius_mcp import (
    HARD_MAX_COST_USD,
    DEFAULT_DNS_SPACE,
    BruteGeniusClient,
    BruteGeniusError,
)
from dns_client import DNSClient, DNSClientError

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("admin")

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
BUILD = "B"
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
if not ADMIN_TOKEN:
    # Fail closed: never run with a default/guessable secret.
    raise RuntimeError("ADMIN_TOKEN environment variable must be set")


def require_admin_token(x_admin_token: str = Header(..., alias="X-Admin-Token")) -> None:
    if not secrets.compare_digest(
        x_admin_token.encode("utf-8"), ADMIN_TOKEN.encode("utf-8")
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Admin-Token",
        )


# ---------------------------------------------------------------------------
# Clients (lazy / singleton style)
# ---------------------------------------------------------------------------
_dns: Optional[DNSClient] = None
_bg: Optional[BruteGeniusClient] = None

# plan_id -> budget (USD) for plans THIS service approved. In-memory: cleared on
# restart, so launches of pre-restart plans must be re-planned. Kill is exempt.
_approved_plans: Dict[str, float] = {}

# "zone:name" -> A/B split this service created (record ids, weights, labels).
# In-memory like the plan registry: a restart forgets splits (records stay in DNS).
_ab_splits: Dict[str, Dict[str, Any]] = {}


def get_dns() -> DNSClient:
    global _dns
    if _dns is None:
        _dns = DNSClient()
    return _dns


def get_bg() -> BruteGeniusClient:
    global _bg
    if _bg is None:
        _bg = BruteGeniusClient()
    return _bg


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------
class RecordCreate(BaseModel):
    zone: str
    name: str
    type: str = Field(..., alias="type_")
    content: str
    ttl: int = 300
    priority: Optional[int] = None
    weight: Optional[int] = None
    extra: Optional[Dict[str, Any]] = None

    class Config:
        populate_by_name = True


class RecordUpdate(BaseModel):
    content: Optional[str] = None
    ttl: Optional[int] = None
    weight: Optional[int] = None
    priority: Optional[int] = None
    extra: Optional[Dict[str, Any]] = None


class PlanRequest(BaseModel):
    space: Optional[Dict[str, List[Any]]] = None
    objective: str = "minimize_latency_and_cost"
    max_cost_usd: float = Field(default=HARD_MAX_COST_USD, le=HARD_MAX_COST_USD)
    chip: str = "h100"
    nodes: int = 1


class LaunchRequest(BaseModel):
    plan_id: str
    chip: Optional[str] = None
    nodes: Optional[int] = None


class KillRequest(BaseModel):
    plan_id: str


class SplitVariant(BaseModel):
    content: str  # e.g. IP or hostname of the host serving this variant
    weight: int = Field(default=50, ge=0, le=65535)
    label: Optional[str] = None  # e.g. the model checkpoint behind it: "sq4", "sq2", "fp16"


class SplitCreate(BaseModel):
    zone: str
    name: str
    record_type: str = "A"
    ttl: int = Field(default=60, ge=1)
    a: SplitVariant
    b: SplitVariant


class SplitShift(BaseModel):
    zone: str
    name: str
    weight_a: int = Field(..., ge=0, le=65535)
    weight_b: int = Field(..., ge=0, le=65535)


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="DNS Brute Genius Admin",
    description="Secure admin API for DNS record management + Brute Genius combinatorial optimisation",
    version="1.2.0",
)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "build": BUILD}


# ========================= DNS endpoints =========================

@app.post(
    "/admin/dns/records",
    dependencies=[Depends(require_admin_token)],
    status_code=status.HTTP_201_CREATED,
)
def create_dns_record(body: RecordCreate) -> Dict[str, Any]:
    try:
        client = get_dns()
        record = client.create_record(
            zone=body.zone,
            name=body.name,
            type_=body.type,
            content=body.content,
            ttl=body.ttl,
            priority=body.priority,
            weight=body.weight,
            extra=body.extra,
        )
        return {"ok": True, "record": record}
    except DNSClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get(
    "/admin/dns/records",
    dependencies=[Depends(require_admin_token)],
)
def list_dns_records(
    zone: str,
    name: Optional[str] = None,
    type_: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        client = get_dns()
        records = client.list_records(zone, name=name, type_=type_)
        return {"ok": True, "records": records}
    except DNSClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.patch(
    "/admin/dns/records/{record_id}",
    dependencies=[Depends(require_admin_token)],
)
def update_dns_record(
    zone: str,
    record_id: str,
    body: RecordUpdate,
) -> Dict[str, Any]:
    try:
        client = get_dns()
        record = client.update_record(
            zone=zone,
            record_id=record_id,
            content=body.content,
            ttl=body.ttl,
            weight=body.weight,
            priority=body.priority,
            extra=body.extra,
        )
        return {"ok": True, "record": record}
    except DNSClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.delete(
    "/admin/dns/records/{record_id}",
    dependencies=[Depends(require_admin_token)],
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_dns_record(zone: str, record_id: str) -> None:
    try:
        client = get_dns()
        client.delete_record(zone, record_id)
    except DNSClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# ========================= DNS A/B weighted split =========================
# Two records, same name, different content, different weights. Weights are
# RELATIVE (90/10 and 9/1 are the same split). See docs/WEIGHTS.md for caveats:
# resolver caching means the split is approximate and changes take ~TTL to land.

def _record_id(rec: Any) -> Optional[str]:
    if isinstance(rec, dict):
        rid = rec.get("id")
        if rid is None and isinstance(rec.get("result"), dict):
            rid = rec["result"].get("id")
        return None if rid is None else str(rid)
    return None


def _split_key(zone: str, name: str) -> str:
    return f"{zone}:{name}"


def _split_view(entry: Dict[str, Any]) -> Dict[str, Any]:
    wa, wb = entry["a"]["weight"], entry["b"]["weight"]
    total = wa + wb
    return {
        **entry,
        "share_a": round(wa / total, 4) if total else 0.0,
        "share_b": round(wb / total, 4) if total else 0.0,
    }


@app.post(
    "/admin/dns/ab",
    dependencies=[Depends(require_admin_token)],
    status_code=status.HTTP_201_CREATED,
)
def create_ab_split(body: SplitCreate) -> Dict[str, Any]:
    if body.a.weight + body.b.weight == 0:
        raise HTTPException(status_code=422, detail="at least one weight must be greater than 0")
    if body.a.content == body.b.content:
        raise HTTPException(status_code=422, detail="a and b must point at different content")
    key = _split_key(body.zone, body.name)
    if key in _ab_splits:
        raise HTTPException(
            status_code=409,
            detail="split already exists for this zone/name; use PATCH /admin/dns/ab/weights",
        )
    dns = get_dns()
    created: List[Any] = []
    try:
        for variant in (body.a, body.b):
            rec = dns.create_record(
                zone=body.zone,
                name=body.name,
                type_=body.record_type,
                content=variant.content,
                ttl=body.ttl,
                weight=variant.weight,
            )
            created.append(rec)
            if _record_id(rec) is None:
                raise DNSClientError("provider response had no record id")
    except DNSClientError as exc:
        rolled_back: List[str] = []
        stuck: List[str] = []
        for rec in created:
            rid = _record_id(rec)
            try:
                if rid is None:
                    raise DNSClientError("no record id to roll back")
                dns.delete_record(body.zone, rid)
                rolled_back.append(rid)
            except DNSClientError:
                stuck.append(rid or "unknown-id")
        logger.error("A/B split create failed (%s); rolled_back=%s stuck=%s", exc, rolled_back, stuck)
        raise HTTPException(
            status_code=502,
            detail={"message": str(exc), "rolled_back": rolled_back, "needs_manual_cleanup": stuck},
        ) from exc

    entry = {
        "zone": body.zone,
        "name": body.name,
        "type": body.record_type.upper(),
        "ttl": body.ttl,
        "a": {"id": _record_id(created[0]), "content": body.a.content, "weight": body.a.weight, "label": body.a.label},
        "b": {"id": _record_id(created[1]), "content": body.b.content, "weight": body.b.weight, "label": body.b.label},
    }
    _ab_splits[key] = entry
    logger.info("A/B split created %s a=%s/%s b=%s/%s", key, body.a.label, body.a.weight, body.b.label, body.b.weight)
    return {"ok": True, "split": _split_view(entry)}


@app.get(
    "/admin/dns/ab",
    dependencies=[Depends(require_admin_token)],
)
def list_ab_splits() -> Dict[str, Any]:
    return {"ok": True, "splits": [_split_view(e) for e in _ab_splits.values()]}


@app.patch(
    "/admin/dns/ab/weights",
    dependencies=[Depends(require_admin_token)],
)
def shift_ab_weights(body: SplitShift) -> Dict[str, Any]:
    if body.weight_a + body.weight_b == 0:
        raise HTTPException(status_code=422, detail="at least one weight must be greater than 0")
    key = _split_key(body.zone, body.name)
    entry = _ab_splits.get(key)
    if entry is None:
        raise HTTPException(
            status_code=404,
            detail="no A/B split registered for this zone/name (registry is in-memory)",
        )
    dns = get_dns()
    old_a = entry["a"]["weight"]
    try:
        dns.update_record(body.zone, entry["a"]["id"], weight=body.weight_a)
    except DNSClientError as exc:  # nothing changed yet
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    try:
        dns.update_record(body.zone, entry["b"]["id"], weight=body.weight_b)
    except DNSClientError as exc:
        try:  # restore A so the pair is not left half-shifted
            dns.update_record(body.zone, entry["a"]["id"], weight=old_a)
            restored = True
        except DNSClientError:
            restored = False
        raise HTTPException(
            status_code=502, detail={"message": str(exc), "a_restored": restored}
        ) from exc
    entry["a"]["weight"], entry["b"]["weight"] = body.weight_a, body.weight_b
    logger.info("A/B split shifted %s a=%s b=%s", key, body.weight_a, body.weight_b)
    return {"ok": True, "split": _split_view(entry)}


# ========================= Brute Genius endpoints =========================

@app.post(
    "/admin/brute/plan",
    dependencies=[Depends(require_admin_token)],
)
def brute_plan(body: PlanRequest) -> Dict[str, Any]:
    """
    Always probes XPUs first, then asks Brute Genius for a costed plan.
    Hard ceiling of $10.00 is enforced; any refusal returns HTTP 402.
    """
    bg = get_bg()
    try:
        # 1. Mandatory accelerator probe
        probe = bg.xpu_probe()
        logger.info("xpu_probe result: %s", probe)

        # 2. Clamp cost
        max_cost = min(body.max_cost_usd, HARD_MAX_COST_USD)
        space = body.space or DEFAULT_DNS_SPACE

        plan = bg.plan(
            space=space,
            objective=body.objective,
            max_cost_usd=max_cost,
            chip=body.chip,
            nodes=body.nodes,
        )

        # 3. Detect refusal (estimate > ceiling)
        #    The real server returns a field such as "refused": true
        #    or "estimated_cost_usd" > max_cost. We normalise both.
        #    Fail closed: a missing/unparseable estimate or plan_id is a refusal.
        raw_estimate = plan.get("estimated_cost_usd")
        if raw_estimate is None:
            raw_estimate = plan.get("cost_usd")
        try:
            estimated = float(raw_estimate)
        except (TypeError, ValueError):
            estimated = float("inf")
        plan_id = plan.get("plan_id") or plan.get("id")
        refused = (
            bool(plan.get("refused", False))
            or estimated > max_cost
            or not plan_id
        )

        if refused:
            logger.warning(
                "Plan refused – estimated $%s vs ceiling $%.2f (plan_id=%s)",
                estimated,
                max_cost,
                plan_id,
            )
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={
                    "message": "Brute Genius plan refused – cost exceeds ceiling",
                    "estimated_cost_usd": None if estimated == float("inf") else estimated,
                    "max_cost_usd": max_cost,
                    "plan": plan,
                },
            )

        _approved_plans[str(plan_id)] = max_cost
        logger.info(
            "Accepted plan_id=%s max_cost_usd=%.2f estimated=%.2f",
            plan_id,
            max_cost,
            estimated,
        )
        return {
            "ok": True,
            "plan_id": plan_id,
            "max_cost_usd": max_cost,
            "estimated_cost_usd": estimated,
            "xpu_probe": probe,
            "plan": plan,
        }
    except BruteGeniusError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post(
    "/admin/brute/launch",
    dependencies=[Depends(require_admin_token)],
)
def brute_launch(body: LaunchRequest) -> Dict[str, Any]:
    """
    Launch a previously planned job.
    Every launch is logged with plan_id and the hard $10 ceiling.
    """
    budget = _approved_plans.get(body.plan_id)
    if budget is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unknown plan_id: only plans approved by this service can be launched",
        )
    bg = get_bg()
    try:
        logger.info(
            "LAUNCH plan_id=%s max_cost_usd=%.2f (plan budget) hard_ceiling=%.2f",
            body.plan_id,
            budget,
            HARD_MAX_COST_USD,
        )
        result = bg.launch(
            plan_id=body.plan_id,
            chip=body.chip,
            nodes=body.nodes,
        )
        return {"ok": True, "result": result}
    except BruteGeniusError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post(
    "/admin/brute/kill",
    dependencies=[Depends(require_admin_token)],
)
def brute_kill(body: KillRequest) -> Dict[str, Any]:
    """Immediate emergency stop – halt all billing for the plan."""
    bg = get_bg()
    try:
        result = bg.kill(body.plan_id)
        logger.warning("KILLED plan_id=%s", body.plan_id)
        return {"ok": True, "result": result}
    except BruteGeniusError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get(
    "/admin/brute/status/{plan_id}",
    dependencies=[Depends(require_admin_token)],
)
def brute_status(plan_id: str) -> Dict[str, Any]:
    bg = get_bg()
    try:
        return {"ok": True, "status": bg.status(plan_id)}
    except BruteGeniusError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get(
    "/admin/brute/results/{plan_id}",
    dependencies=[Depends(require_admin_token)],
)
def brute_results(plan_id: str) -> Dict[str, Any]:
    bg = get_bg()
    try:
        return {"ok": True, "results": bg.results(plan_id)}
    except BruteGeniusError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
