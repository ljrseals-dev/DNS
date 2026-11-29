# Putting a Hard Dollar Ceiling Between an Admin API and a Paid Search Engine

**DNS Brute Genius Admin: design notes, credits, and honest limitations**

*[YOUR NAME] · November 2026 · v1.1 (A/B builds)*

---

## Abstract

I wanted to tune DNS settings (TTL, record weight, failover mode) for a service in front of a quantized local LLM, and I wanted a combinatorial search tool to do the tuning. The tool I found, Brute Genius by Lewis James Seals Jr (ljrseals-dev), spends real GPU money. So the real question wasn't "how do I call it" but "how do I make sure I can never be surprised by the bill." This paper describes the small three-file service I built around that question, who made the pieces I'm standing on, and where my version is still weak.

## 1. Where this came from

I started from a few X posts about Shifter quantization (SQ2/SQ4) and about Lewis James Seals Jr's (ljrseals-dev) MCP tools. My notes from that reading claimed large speedups for 2-bit quantization and a few-percent accuracy loss. I did not verify those numbers myself, and nothing in this repo depends on them. They are the *reason* I care about latency and cost at the DNS layer, not a result I'm reporting.

The workflow itself comes from Lewis James Seals Jr's other two tools. **5-Senses** looks at and verifies things (files, imports, tests). **coding-agent** writes code. I wrote a Master Prompt that makes the second never claim "done" without the first confirming it.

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

I'd rather you hear these from me. Items 1-4 from v1.0 were fixed in the v1.1 security patch (`0001-security-hardening.patch`); the rest remain.

1. ~~Default admin token.~~ **Fixed:** the app now refuses to start without `ADMIN_TOKEN`.
2. ~~Non-constant-time compare.~~ **Fixed:** `secrets.compare_digest`.
3. ~~Missing estimate passes as $0.~~ **Fixed:** a missing/unparseable estimate or missing `plan_id` is treated as a refusal (402). Still true: the ceiling is only as real as the server's cooperation, since I clamp what I *send*.
4. ~~Launch doesn't check the plan.~~ **Fixed:** launch only accepts plans this service approved (409 otherwise) and logs the plan's budget. The registry is in-memory, so a restart forgets approved plans; kill is deliberately exempt.
5. **stdio transport spawns a new process per call.** Fine for a demo; a real MCP session needs a persistent client.
6. **DNS client assumes one REST shape** (`/zones/{zone}/records`). Cloudflare and others differ. Provider adapters or Lexicon are the next step.
7. **Minimal auth for a spend-capable API.** No rate limiting, binds to `0.0.0.0`. Put it behind a private network or reverse proxy.

## 6. What's next

A persistent plan registry; a persistent MCP session; provider adapters; and finally using the search to tune a real record set and report actual before/after latency.

## 6b. A/B build

Rather than overwrite v1.0, the repo ships two builds behind one launcher (`BUILD=A|B`). **A** is the original v1.0; **B** is the hardened v1.1. Shared modules are identical; only the admin app differs (`docs/A-to-B.diff`). `/health` reports the build. The test suite runs the same contract tests against both (auth, probe-before-plan, 402, $10 clamp, kill), then asserts the differences: B fails closed and rejects unknown launches, while A's tests record the gaps (a missing estimate passes as $0; any `plan_id` can be launched). That keeps the comparison reproducible instead of anecdotal. A is for comparison only.

A note on "weights": the open limitations in §5 are code and protocol issues (process-per-call stdio, a single assumed DNS REST shape, no rate limiting). They are not a model-weights problem. DNS record *weights* are a search dimension in the Brute Genius space (and are how weighted traffic splits are done), but tuning them cannot fix authentication or transport design.

## 6c. Weights, revisited

I first said the open limitations might come from "not having the proper weights." On review they don't, but weights *are* the right lever for the original goal, so Build B now has a weighted A/B traffic split (`/admin/dns/ab`): two records under one name with relative weights, rollback on partial failure, and a shift endpoint that restores the first record if the second update fails. Each side takes a `label` so it can name the model checkpoint behind it (for example an SQ4 versus an SQ2 host). The repo contains no Shifter code and I have not verified Shifter's numbers; the split only routes traffic. DNS caching makes splits approximate and slow to change (about one TTL), and the split registry is in-memory. Details and the measurement protocol are in `docs/WEIGHTS.md`.

## 7. Credit

Full list in `CREDITS.md`. In short: **Lewis James Seals Jr (ljrseals-dev)** made Brute Genius, 5-Senses, and coding-agent, and the cost-ceiling idea is theirs. The open-source stack is FastAPI, Pydantic, Uvicorn, Requests, HTTPX; the protocol is MCP. The Shifter and ResonX.pro ideas informed my thinking but aren't implemented here. AI assistants helped me draft and I own the result.
