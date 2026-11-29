# Putting a Hard Dollar Ceiling Between an Admin API and a Paid Search Engine

**DNS Brute Genius Admin: design notes, credits, and honest limitations**

*[YOUR NAME] · November 2026 · v1.0*

---

## Abstract

I wanted to tune DNS settings (TTL, record weight, failover mode) for a service in front of a quantized local LLM, and I wanted a combinatorial search tool to do the tuning. The tool I found, Brute Genius by ljrseals-dev, spends real GPU money. So the real question wasn't "how do I call it" but "how do I make sure I can never be surprised by the bill." This paper describes the small three-file service I built around that question, who made the pieces I'm standing on, and where my version is still weak.

## 1. Where this came from

I started from a few X posts about Shifter quantization (SQ2/SQ4) and about ljrseals-dev's MCP tools. My notes from that reading claimed large speedups for 2-bit quantization and a few-percent accuracy loss. I did not verify those numbers myself, and nothing in this repo depends on them. They are the *reason* I care about latency and cost at the DNS layer, not a result I'm reporting.

The workflow itself comes from ljrseals-dev's other two tools. **5-Senses** looks at and verifies things (files, imports, tests). **coding-agent** writes code. I wrote a Master Prompt that makes the second never claim "done" without the first confirming it.

## 2. What I built

Three flat files:

| File | Job |
|---|---|
| `dns_client.py` | `requests`-based client: create, list, update, delete records. Auth via env vars. |
| `brute_genius_mcp.py` | JSON-RPC 2.0 client for the Brute Genius MCP server over HTTP or stdio. |
| `admin_main.py` | FastAPI app; every `/admin/*` route needs an `X-Admin-Token` header. |

The default search space is small on purpose: 3 TTLs × 3 weights × 2 failover modes = **18 combinations**.

## 3. The safety design

The whole point is the money rules, so they are layered rather than trusted to one place:

1. **Constant ceiling.** `HARD_MAX_COST_USD = 10.00`, defined once in `brute_genius_mcp.py`.
2. **Three clamps.** Pydantic rejects any request with `max_cost_usd > 10` (HTTP 422). The route clamps with `min()`. The client clamps again before calling the tool.
3. **Probe first.** `xpu_probe` runs before every `brute_genius_plan`, and its result is returned to the caller.
4. **402 on refusal.** If the plan is flagged refused, or its estimate exceeds the ceiling, the API returns HTTP 402 with the estimate in the body.
5. **Audited launches.** Every launch logs `plan_id` and the ceiling.
6. **Independent kill.** `POST /admin/brute/kill` calls `brute_genius_kill` directly. It doesn't depend on plan or launch state, so an operator can stop billing even if state is confused.

## 4. How I verified it, and what I didn't

- **Done:** all three files parse (`ast.parse`) and line counts and SHA-256 prefixes are in the README manifest.
- **Written but not run by me:** an offline test suite (`tests/test_admin.py`) that mocks the Brute Genius client and checks probe-before-plan ordering, 402 on over-ceiling, 422 above $10, auth rejection, and kill. The environment where I assembled the repo had no network access to install FastAPI, so the import smoke test and `pytest` were **not executed** there. CI is configured to run both on first push. Treat them as unproven until you see green.
- **Never run:** anything against a real Brute Genius server or a real DNS provider.

## 5. Known limitations (please read)

I'd rather you hear these from me:

1. **Default admin token.** `admin_main.py` falls back to `"change-me-in-production"` if `ADMIN_TOKEN` is unset. That violates my own "no hard-coded secrets" rule. Fix: fail at startup when the variable is missing.
2. **Non-constant-time compare.** The token check uses `!=`. Use `secrets.compare_digest`.
3. **The ceiling is only as real as the server's cooperation.** My client clamps what it *sends*. If the server ignores `max_cost_usd`, or reports its estimate under a key I don't read, a missing estimate becomes `0.0` and the plan passes. Fail closed: treat a missing estimate as a refusal.
4. **Launch doesn't check the plan.** `/admin/brute/launch` accepts any `plan_id`; it does not confirm the plan was approved by *this* service. The logged "ceiling" is the constant, not the plan's actual budget.
5. **stdio transport spawns a new process per call.** Fine for a demo; a real MCP session needs a persistent client.
6. **DNS client assumes one REST shape** (`/zones/{zone}/records`). Cloudflare and others differ (`/dns_records`, zone IDs, envelopes). Provider adapters or Lexicon are the next step.
7. **Dead-simple auth for a spend-capable API.** No rate limiting, no per-call audit trail beyond logs, binds to `0.0.0.0`. Put it behind a private network or reverse proxy.

## 6. What's next

Fail-closed estimates; startup check for the token; plan registry so launch only accepts plans this service approved; a persistent MCP session; provider adapters; and finally using the search to tune a real record set and report actual before/after latency.

## 7. Credit

Full list in `CREDITS.md`. In short: **ljrseals-dev** made Brute Genius, 5-Senses, and coding-agent, and the cost-ceiling idea is theirs. The open-source stack is FastAPI, Pydantic, Uvicorn, Requests, HTTPX; the protocol is MCP. The Shifter and ResonX.pro ideas informed my thinking but aren't implemented here. AI assistants helped me draft and I own the result.
