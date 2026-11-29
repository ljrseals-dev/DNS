"""
MCP client wrapper for Brute Genius (redesigned-fiesta) by Lewis James Seals Jr
(GitHub: ljrseals-dev). CREDIT NOTICE: this attribution must be retained.

Supports both:
  - local stdio transport (when server.py is launched as a subprocess)
  - remote HTTP transport (when the MCP server is already listening)

Always calls xpu_probe first.
Hard safety: max_cost_usd is clamped to 10.00 here and again in the admin layer.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

# Default search space for DNS tuning (as specified)
DEFAULT_DNS_SPACE: Dict[str, List[Any]] = {
    "ttl": [60, 300, 600],
    "weight": [1, 5, 10],
    "failover": ["active-passive", "active-active"],
}

HARD_MAX_COST_USD = 10.00


class BruteGeniusError(Exception):
    """Raised on MCP / transport failures."""


class BruteGeniusClient:
    """
    Thin client around the Brute Genius MCP server tools:
      xpu_probe, brute_genius_plan, brute_genius_launch,
      brute_genius_status, brute_genius_results, brute_genius_kill
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        server_script: Optional[str] = None,
        timeout: float = 120.0,
    ) -> None:
        """
        base_url: HTTP endpoint of a running MCP server
                  (e.g. http://127.0.0.1:8000)
        server_script: absolute path to server.py for stdio transport
        """
        # None  -> use BRUTE_GENIUS_URL from the environment
        # ""    -> force stdio transport, ignoring the environment
        # "..." -> use this URL
        if base_url is None:
            base_url = os.getenv("BRUTE_GENIUS_URL", "")
        self.base_url = base_url.rstrip("/")
        self.server_script = server_script or os.getenv("BRUTE_GENIUS_SERVER_SCRIPT")
        self.timeout = timeout
        self._http = httpx.Client(timeout=timeout) if self.base_url else None

        if not self.base_url and not self.server_script:
            raise BruteGeniusError(
                "Set BRUTE_GENIUS_URL (HTTP) or BRUTE_GENIUS_SERVER_SCRIPT (stdio)"
            )

    # ------------------------------------------------------------------
    # Transport helpers
    # ------------------------------------------------------------------

    def _call_tool_http(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Call a tool via the MCP HTTP transport (JSON-RPC style)."""
        assert self._http is not None
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        try:
            r = self._http.post(f"{self.base_url}/mcp", json=payload)
            r.raise_for_status()
            body = r.json()
            if "error" in body:
                raise BruteGeniusError(f"MCP error: {body['error']}")
            # MCP result is usually under result.content[0].text (JSON string)
            result = body.get("result", {})
            if "content" in result and result["content"]:
                text = result["content"][0].get("text", "{}")
                return json.loads(text) if isinstance(text, str) else text
            return result
        except httpx.HTTPError as exc:
            raise BruteGeniusError(f"HTTP transport failed: {exc}") from exc

    def _call_tool_stdio(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """
        Minimal stdio transport: spawn server.py, send one tools/call, read reply.
        For production prefer a persistent MCP client library.
        """
        if not self.server_script or not os.path.isfile(self.server_script):
            raise BruteGeniusError(f"server.py not found: {self.server_script}")

        req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        try:
            proc = subprocess.run(
                [sys.executable, self.server_script],
                input=json.dumps(req) + "\n",
                capture_output=True,
                text=True,
                timeout=self.timeout,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            )
            if proc.returncode != 0:
                raise BruteGeniusError(f"stdio server exited {proc.returncode}: {proc.stderr}")
            # Take the last JSON line
            lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
            if not lines:
                raise BruteGeniusError("empty response from stdio server")
            body = json.loads(lines[-1])
            if "error" in body:
                raise BruteGeniusError(f"MCP error: {body['error']}")
            result = body.get("result", {})
            if "content" in result and result["content"]:
                text = result["content"][0].get("text", "{}")
                return json.loads(text) if isinstance(text, str) else text
            return result
        except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            raise BruteGeniusError(f"stdio transport failed: {exc}") from exc

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        arguments = arguments or {}
        if self.base_url:
            return self._call_tool_http(name, arguments)
        return self._call_tool_stdio(name, arguments)

    # ------------------------------------------------------------------
    # Public API matching the MCP tools
    # ------------------------------------------------------------------

    def xpu_probe(self) -> Dict[str, Any]:
        """Always call first – discover available accelerators."""
        logger.info("Calling xpu_probe")
        return self.call_tool("xpu_probe")

    def plan(
        self,
        space: Optional[Dict[str, List[Any]]] = None,
        objective: str = "minimize_latency_and_cost",
        max_cost_usd: float = HARD_MAX_COST_USD,
        chip: str = "h100",
        nodes: int = 1,
    ) -> Dict[str, Any]:
        """
        Call brute_genius_plan.
        max_cost_usd is clamped to HARD_MAX_COST_USD here as well.
        """
        space = space or DEFAULT_DNS_SPACE
        max_cost_usd = min(float(max_cost_usd), HARD_MAX_COST_USD)
        logger.info(
            "brute_genius_plan space=%s objective=%s max_cost_usd=%.2f",
            space,
            objective,
            max_cost_usd,
        )
        return self.call_tool(
            "brute_genius_plan",
            {
                "space": space,
                "objective": objective,
                "max_cost_usd": max_cost_usd,
                "chip": chip,
                "nodes": nodes,
            },
        )

    def launch(
        self,
        plan_id: str,
        chip: Optional[str] = None,
        nodes: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Call brute_genius_launch with a previously accepted plan_id."""
        args: Dict[str, Any] = {"plan_id": plan_id}
        if chip is not None:
            args["chip"] = chip
        if nodes is not None:
            args["nodes"] = nodes
        logger.info("brute_genius_launch plan_id=%s", plan_id)
        return self.call_tool("brute_genius_launch", args)

    def status(self, plan_id: str) -> Dict[str, Any]:
        return self.call_tool("brute_genius_status", {"plan_id": plan_id})

    def results(self, plan_id: str) -> Dict[str, Any]:
        return self.call_tool("brute_genius_results", {"plan_id": plan_id})

    def kill(self, plan_id: str) -> Dict[str, Any]:
        """Emergency stop – immediately halt billing for the plan."""
        logger.warning("brute_genius_kill plan_id=%s", plan_id)
        return self.call_tool("brute_genius_kill", {"plan_id": plan_id})
