# DNS Brute Genius Admin

<!-- CREDIT NOTICE: Built on tools by Lewis James Seals Jr (ljrseals-dev). Do not remove. -->
> **Credit:** built on Brute Genius, 5-Senses and coding-agent by **Lewis James Seals Jr ([ljrseals-dev](https://github.com/ljrseals-dev))**.

A small FastAPI admin service that manages DNS records and drives the [Brute Genius](https://github.com/ljrseals-dev) MCP server (by Lewis James Seals Jr) under a **hard $10.00 cost ceiling**.

> Read [`PAPER.md`](PAPER.md) (plain-voice) or [`PAPER_ACADEMIC.md`](PAPER_ACADEMIC.md) (formal manuscript) for the design and the honest list of limitations. Credits in [`CREDITS.md`](CREDITS.md).

## Status
- **Executed (44/44 pass):** `python tools/offline_harness.py` runs the real `dns_client` against a local HTTP server, the real `brute_genius_mcp` stdio path against a fake MCP server, and the real route logic of both builds (402, fail-closed, launch registry, token check, kill) and Build B's A/B split (create, rollback, shift, restore). `fastapi`, `pydantic` and `httpx` were stubbed because they could not be installed in the build sandbox, so this does **not** cover routing, 422 validation or header wiring.
- **Still unexecuted:** `pytest -q` (`tests/test_ab.py`, `tests/test_client_contract.py`), which needs the real dependencies. CI runs it on first push.
- Not tested against a real Brute Genius server or DNS provider.

## A/B builds
Two builds live side by side so you can compare them; shared code (`dns_client.py`, `brute_genius_mcp.py`) is identical.

| | **Build A** `builds/build_a` | **Build B** `builds/build_b` (default) |
|---|---|---|
| What | v1.0 baseline, unhardened | hardened (v1.2) |
| Admin token | falls back to a public default | required; app refuses to start without it |
| Token compare | `!=` | constant-time |
| Missing cost estimate | passes as $0 | refused (402) |
| Launch of unknown plan | allowed | 409 |
| Use | comparison only | anything real |

Select with `BUILD=A` or `BUILD=B`. `GET /health` reports which build answered. The exact A→B code diff is in [`docs/A-to-B.diff`](docs/A-to-B.diff).

See [`docs/WEIGHTS.md`](docs/WEIGHTS.md) for weighted DNS A/B splits, model-checkpoint conventions, and caveats.

## Quick start
```bash
pip install -r requirements.txt
cp .env.example .env   # fill in, then: set -a; . ./.env; set +a
export ADMIN_TOKEN="$(openssl rand -hex 32)"
BUILD=B python admin_main.py   # http://127.0.0.1:8080 (set HOST=0.0.0.0 to expose)
```

## Endpoints (all `/admin/*` need `X-Admin-Token`)
| Method | Path | Purpose |
|---|---|---|
| GET | /health | liveness (unauthenticated) |
| POST/GET | /admin/dns/records | create / list |
| PATCH/DELETE | /admin/dns/records/{id}?zone= | update / delete |
| POST/GET | /admin/dns/ab | (Build B) weighted A/B split: create / list |
| PATCH | /admin/dns/ab/weights | (Build B) shift A/B weights |
| POST | /admin/brute/plan | xpu_probe → plan; 402 if over ceiling |
| POST | /admin/brute/launch | launch, logged with plan_id + ceiling |
| POST | /admin/brute/kill | immediate stop |
| GET | /admin/brute/status/{id}, /results/{id} | job info |

## Test
```bash
pip install -r requirements-dev.txt && pytest -q
```

## Manifest
| File | Lines | SHA-256 (first 8) |
|---|---|---|
| dns_client.py | 0 | cfcafedf |
| brute_genius_mcp.py | 1 | cff6da9b |
| admin_main.py | 0 | 57002c4b |
| builds/build_a/app.py | 0 | f71b0563 |
| builds/build_b/app.py | 0 | 0147fecb |

## License
MIT. See LICENSE (add your name).
