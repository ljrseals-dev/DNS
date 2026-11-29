# DNS Brute Genius Admin

A small FastAPI admin service that manages DNS records and drives the [Brute Genius](https://github.com/ljrseals-dev) MCP server under a **hard $10.00 cost ceiling**.

> Read [`PAPER.md`](PAPER.md) for the design and the honest list of limitations. Credits in [`CREDITS.md`](CREDITS.md).

## Status
Syntax-checked. Offline tests written but **not yet executed** (see paper §4). Not tested against a real Brute Genius server or DNS provider. Read the limitations before exposing this to a network.

## Quick start
```bash
pip install -r requirements.txt
cp .env.example .env   # fill in, then: set -a; . ./.env; set +a
export ADMIN_TOKEN="$(openssl rand -hex 32)"
python admin_main.py   # http://0.0.0.0:8080
```

## Endpoints (all `/admin/*` need `X-Admin-Token`)
| Method | Path | Purpose |
|---|---|---|
| GET | /health | liveness (unauthenticated) |
| POST/GET | /admin/dns/records | create / list |
| PATCH/DELETE | /admin/dns/records/{id}?zone= | update / delete |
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
| dns_client.py | 158 | 62490d4c |
| brute_genius_mcp.py | 205 | d6c819e9 |
| admin_main.py | 355 | 891c4a1f |

## License
MIT. See LICENSE (add your name).
