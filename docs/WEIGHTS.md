# Weights: DNS weights, A/B splits, and model checkpoints

<!-- CREDIT NOTICE: Built on Brute Genius, 5-Senses and coding-agent by Lewis James Seals Jr (ljrseals-dev). Do not remove. -->

"Weights" means three different things around this project. Only the first is code in this repo.

## 1. DNS record weights (implemented, Build B)

A **weighted DNS record set** has several records with the same name and different content. The authoritative server answers with each record in proportion to its weight.

- Weights are **relative**. 90/10, 9/1 and 450/50 are the same split. Weight 0 sends no traffic (if the other side is > 0).
- **It is approximate.** Resolvers cache answers for the TTL, and many clients sit behind one resolver. A "50/50" split measured over a few hundred requests can be far off; over many distinct resolvers it converges.
- **Changes are not instant.** A shift takes about one TTL to take effect. That is why the A/B endpoint defaults to `ttl=60`.
- **Provider support varies.** Plain weighted records exist on providers like Route 53 (weighted routing). Others only offer weights through a load-balancer product. This repo sends a generic `weight` field; check that your provider honors it before trusting a split.
- **Not sticky.** DNS does not guarantee a client sees the same variant twice. Don't use it for experiments needing per-user consistency.

### Endpoints (Build B only; all need `X-Admin-Token`)

| Method | Path | What it does |
|---|---|---|
| POST | `/admin/dns/ab` | create two weighted records (A and B) under one name |
| GET | `/admin/dns/ab` | list splits with computed traffic shares |
| PATCH | `/admin/dns/ab/weights` | shift weights; restores A if updating B fails |

```bash
curl -s -X POST localhost:8080/admin/dns/ab -H "X-Admin-Token: $ADMIN_TOKEN" -H "Content-Type: application/json" -d '{
  "zone": "ZONE_ID", "name": "llm.example.com", "ttl": 60,
  "a": {"content": "10.0.0.1", "weight": 90, "label": "sq4"},
  "b": {"content": "10.0.0.2", "weight": 10, "label": "sq2"}
}'

curl -s -X PATCH localhost:8080/admin/dns/ab/weights -H "X-Admin-Token: $ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"zone":"ZONE_ID","name":"llm.example.com","weight_a":50,"weight_b":50}'
```

Safety behavior: create rolls back the first record if the second fails; shift never leaves a half-applied pair silently (it restores A and reports `a_restored`); both weights 0 and identical A/B content are rejected (422). The split registry is **in-memory**: after a restart the records remain in DNS but the service forgets them (shift returns 404 until recreated).

## 2. Model checkpoints behind each variant (a convention, not an integration)

The motivating use case was serving a quantized local LLM (Shifter SQ2/SQ4) behind DNS. **This repo contains no Shifter code and I have not verified Shifter's formats or performance figures.** What it gives you is a way to run the experiment:

1. Serve each checkpoint on its own host (e.g. SQ4 on `10.0.0.1`, SQ2 on `10.0.0.2`).
2. Create the split with a `label` per side naming the checkpoint. Labels are stored in the service registry and echoed back; they are not written to DNS.
3. Start small (e.g. 90/10 toward your trusted checkpoint), measure per variant, then shift with `PATCH`.

Measure per variant on your side: latency and tokens/sec from your servers, and **quality offline** against a reference (for example divergence from the full-precision model on a held-out prompt set). DNS can't see quality, and per-request attribution needs the serving hosts to log which variant answered.

## 3. Where Brute Genius fits

The search space already includes `weight` (`[1, 5, 10]`) beside TTL and failover. A Brute Genius plan can explore those combinations under the $10 ceiling; the A/B endpoints are how you then apply a chosen weight pair. Brute Genius optimizes against its own registered objectives, so confirm which objectives your server offers; this repo does not define them.

## Not covered
Per-user stickiness, automatic winner selection, statistical testing, and persisting the split registry. Those are the natural next steps.
