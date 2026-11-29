<!-- CREDIT NOTICE: Built on Brute Genius, 5-Senses and coding-agent by Lewis James Seals Jr (ljrseals-dev). Do not remove. -->

# A Fail-Closed Cost-Ceiling Layer for an MCP Search Service, with Weighted DNS Traffic Splitting

**Design, Partial Verification, and Limitations**

[AUTHOR NAME] · November 2026 · software release v1.4.1

---

## Abstract

Combinatorial search services that consume metered accelerator time create a financial-risk problem that is architectural rather than algorithmic. This report describes a small administrative service that places a fixed cost ceiling (USD 10.00) between an authenticated HTTP caller and the Brute Genius search server of Seals Jr, reached through the Model Context Protocol (MCP). The ceiling is enforced redundantly at three layers; a mandatory accelerator probe precedes every costed plan; any plan lacking a parseable cost estimate or identifier is refused; and a termination route operates independently of local state. Two builds are maintained in parallel: a permissive baseline (Build A) and a hardened build (Build B), which additionally provides a weighted two-record DNS traffic split for comparing model-serving endpoints. Verification is partial. The code was syntax-checked and executed under an offline harness (44 of 44 checks passed) in which three framework libraries were stubbed; the framework-level test suite and all interaction with a live search server or DNS provider remain unexecuted. No latency or quality measurements were collected, and none are claimed.

**Keywords:** Model Context Protocol, cost control, fail-closed design, weighted DNS, A/B experimentation.

## 1. Introduction

Tuning DNS parameters (time-to-live, record weight, failover mode) for a service in front of locally hosted, quantized language models defines a small discrete search space. A search engine that executes such a space on rented accelerators converts mistakes into charges. The question addressed here is how an operator-facing API can bound that exposure.

**Contributions.**

1. A three-layer ceiling on the cost parameter, with the ceiling defined once as a constant.
2. Fail-closed plan acceptance: absence or malformed content of the cost estimate or plan identifier is treated as refusal.
3. A paired-build design (A and B) with contract tests executed against both, so that the effect of each hardening measure is recorded rather than asserted.
4. A weighted two-record DNS split with rollback semantics, intended for comparing model-serving endpoints.

**Non-contributions.** No new search algorithm, no performance measurement, and no evaluation against production infrastructure are presented. The statistical and philosophical sources cited below inform the evaluation protocol and the framing, respectively; they are not applied to measured data.

## 2. Background and Related Work

**Brute Genius and MCP.** The search server is the work of Lewis James Seals Jr (GitHub: ljrseals-dev), who also authored the 5-Senses (verification) and coding-agent (code generation) tools that structured the build workflow. The client in this work assumes the tool names `xpu_probe`, `brute_genius_plan`, `brute_genius_launch`, `brute_genius_status`, `brute_genius_results`, and `brute_genius_kill`, exchanged as JSON-RPC 2.0 `tools/call` messages over HTTP or standard I/O [3]. These behaviors were taken from the author's description and were not verified against a running server.

**HTTP semantics.** Refusals are signaled with status 402. RFC 9110 reserves this code for future use [4]; its use here is a deliberate, documented convention of this service and not a standardized meaning.

**DNS weighting and caching.** Weighted record sets distribute answers in proportion to relative weights. Resolver caching for the record TTL (RFC 1035 [5]; clarified in RFC 2181 [6]) implies that realized traffic shares are approximate and that changes propagate on the order of one TTL. Provider support for weights on ordinary records varies.

**Statistical framing.** Madsen's *Statistics for Non-Statisticians* [1] is an applied text covering, among other topics, systematic versus random variation, error sources and planning, and the comparison of two groups. It is used here only to structure the proposed evaluation (Section 5). It does not treat combinatorial search or service-latency bounding, and no such result is attributed to it.

**Epistemological framing (analogy only).** Steiner's *Intuitive Thinking as a Spiritual Path* [2] (translated from *Die Philosophie der Freiheit*, 1894) argues for the joint role of perception and thought in knowledge. The build workflow, in which a perception step (inspection and test execution by 5-Senses) must confirm the outputs of a generation step (coding-agent), is offered as an analogy to that structure. The analogy motivates a process rule, namely that completion is not asserted without an observed verification result; it is not evidence for the architecture's correctness.

## 3. System Architecture

The service consists of three Python modules in a flat package, launched by a selector (`BUILD=A|B`): a requests-based DNS client, a JSON-RPC client for the search server (HTTP and per-call stdio transports), and a FastAPI application. The modules are libraries within one process, not independently deployed services.

### 3.1 Cost-ceiling invariant

`HARD_MAX_COST_USD = 10.00` is defined once. It is enforced (i) at request validation, where a larger `max_cost_usd` yields HTTP 422; (ii) at the route, by `min()`; and (iii) in the client, by `min()` before transmission. Redundancy limits regression risk from a single removed check. It does not bind the server: the ceiling constrains the value sent, and the estimate returned is trusted only to the extent of the fail-closed rule below.

### 3.2 Probe-before-plan and fail-closed acceptance

`xpu_probe` is invoked before every plan, and its result is returned to the caller. A plan is refused (HTTP 402, with the estimate in the body when available) if it is flagged refused, if its estimate exceeds the ceiling, if the estimate is absent or unparseable, or if no plan identifier is returned. Build A instead treats an absent estimate as zero.

### 3.3 Launch registry and independent termination

Build B launches only plans that it previously accepted (HTTP 409 otherwise) and logs the plan's own budget alongside the ceiling. The registry is held in memory. The termination route calls the kill tool directly and is exempt from the registry, so that billing can be stopped when local state is lost.

### 3.4 Weighted A/B split (Build B)

`POST /admin/dns/ab` creates two same-name records with distinct content and relative weights, each with an optional label identifying the served model variant. Creation rolls back the first record if the second fails; `PATCH /admin/dns/ab/weights` restores the first record if the second update fails. Equal content and all-zero weights are rejected. Labels are held in the service registry only.

## 4. Threat Model

**Assets:** the operator's budget, DNS record integrity, and the admin credential.
**Actors:** (a) an unauthenticated network caller; (b) an authenticated operator who makes an error; (c) an upstream server that returns malformed, missing, or understated estimates.

| Threat | Build A | Build B | Residual risk |
|---|---|---|---|
| Unauthenticated access | default shared secret if unset | startup fails without a secret | shared-secret header only; no rate limiting; no transport security provided by the service |
| Timing side channel on the secret | non-constant-time comparison | constant-time comparison | the control is a constant-time shared-secret check, not cryptographic authentication in a stronger sense |
| Oversized budget request | three-layer clamp | three-layer clamp | the server may ignore the value sent |
| Missing or malformed estimate | accepted as zero | refused | an understated but well-formed estimate is accepted |
| Launch of an unknown plan | permitted | refused (409) | registry is volatile; restarts require re-planning |
| Partial DNS update | not applicable | rollback or restore with explicit reporting | provider-side atomicity unknown; records may require manual cleanup, which is reported |

The default network bind is the loopback interface; exposure requires explicit configuration.

## 5. Evaluation Methodology and Status

### 5.1 Paired-build contract testing

The same contract tests (authentication, probe ordering, 402 on excess estimate, 422 above ceiling, kill) are specified against both builds, followed by tests that assert Build B's differences and record Build A's gaps. This yields a reproducible account of the effect of each measure.

### 5.2 What was executed

| Item | Status |
|---|---|
| Static parse of all modules | executed, passed |
| Offline harness: real DNS client against a local HTTP server, real stdio transport against a fake server, route logic of both builds including the split | executed, 44 of 44 passed; `fastapi`, `pydantic`, and `httpx` were stubbed |
| Framework-level suite (`pytest`): routing, request validation, header wiring | written, not executed (dependencies not installable in the build environment) |
| Live search server; live DNS provider | not exercised |

The harness shows that the decision logic behaves as specified under controlled inputs. It does not demonstrate framework integration or real-provider behavior.

### 5.3 Search-space size

The default space comprises 3 TTL values, 3 weight values, and 2 failover modes, giving 3 x 3 x 2 = 18 configurations. The finite space bounds the number of configurations to be evaluated; it does not by itself bound monetary cost, which is bounded by the ceiling. An earlier draft of this work conflated the two, and the distinction is stated here for correctness.

### 5.4 Proposed protocol for the traffic-split experiment (not performed)

Following the distinction between systematic and random variation and the two-group comparison framework in [1], the proposed design is as follows. (i) Fix the primary outcomes in advance (for example, latency percentile and offline quality against a reference model). (ii) Because resolver caching makes requests from one resolver non-independent, aggregate by resolver or client cluster before comparison, and treat the cluster as the unit of analysis. (iii) Allow at least one TTL after every weight change before measurement. (iv) Attribute each request to a variant from server-side logs, since DNS provides no such signal. (v) Report effect sizes with uncertainty, and do not infer quality differences from latency data. No data have been collected under this protocol.

## 6. Limitations

1. Verification is partial (Section 5.2); no claim is made about behavior against a live search server or DNS provider.
2. The ceiling is enforced on the value sent; a server that understates cost is not detected.
3. The stdio transport launches a process per call; a persistent session is needed for sustained use.
4. The DNS client assumes a single REST shape (`/zones/{zone}/records`); common providers differ.
5. Plan and split registries are volatile.
6. Authentication is a single shared secret; there is no rate limiting or audit trail beyond logs.
7. DNS splitting is approximate, slow to change, and not sticky per client.
8. Model-variant labels are metadata only. No quantization tooling is included, and published performance figures for any quantization method were not verified by the authors.

## 7. Conclusion

A fixed ceiling, enforced redundantly and paired with fail-closed acceptance, a probe-first rule, a state-independent kill route, and registry-checked launches, reduces several identified failure modes in the administration of a metered search service. The paired-build structure records the effect of each measure. The strength of this conclusion is limited by the verification status in Section 5.2: the design is specified and logic-checked under controlled inputs, but it is not validated in integration or in production.

## Acknowledgments

This work builds on Brute Genius, 5-Senses, and coding-agent by Lewis James Seals Jr (ljrseals-dev), whose tools define the interface and workflow described here. Drafting was assisted by AI systems; the author is responsible for the content.

## References

1. B. Madsen, *Statistics for Non-Statisticians*, 1st ed. Berlin, Heidelberg: Springer, 2011, doi:10.1007/978-3-642-17656-2. (2nd ed., 2016, doi:10.1007/978-3-662-49349-6.)
2. R. Steiner, *Intuitive Thinking as a Spiritual Path: A Philosophy of Freedom* (Die Philosophie der Freiheit, 1894), trans. M. Lipson. Hudson, NY: Anthroposophic Press, 1995.
3. Model Context Protocol specification, modelcontextprotocol.io.
4. R. Fielding, M. Nottingham, J. Reschke (eds.), "HTTP Semantics," RFC 9110, IETF, 2022.
5. P. Mockapetris, "Domain Names - Implementation and Specification," RFC 1035, IETF, 1987.
6. R. Elz, R. Bush, "Clarifications to the DNS Specification," RFC 2181, IETF, 1997.
7. L. J. Seals Jr, Brute Genius (`redesigned-fiesta`), 5-Senses, and coding-agent, GitHub: ljrseals-dev. Behavior as described by the author; not independently audited.
8. This repository: `docs/WEIGHTS.md`, `docs/A-to-B.diff`, `tools/offline_harness.py`.
