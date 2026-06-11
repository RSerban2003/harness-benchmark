# Benchmark Specification: Harness Reliability under Injected Faults

**Project:** Agentic Revolution (CIDR 2027, submission 2026-08-04) Â· **Status:** Draft v0.1, 2026-06-11 Â· **Author:** Rares Serban

## 1. Purpose and claims served

The paper claims that transactional guarantees for agentic workflows belong in the harness, not the model: idempotent and exactly-once tool effects, atomic multi-step sequences, and recovery after failure. Capability benchmarks cannot test these claims â€” they measure single-run task success under fault-free execution. This benchmark measures whether the *world remains correct* when infrastructure misbehaves mid-task, attributing differences to the harness by holding everything else fixed.

The benchmark serves two claims, in order of dependency:

- **C-MOT (motivation):** existing harnesses (bare ReAct, retry-based, checkpoint/replay) violate consistency and idempotency under realistic infrastructure faults.
- **C-VAL (validation):** a harness providing transactional guarantees preserves them under the same faults, at bounded token/latency overhead â€” including with a weaker model ("good harness, weak model" outperforming "bare harness, strong model" on reliability metrics).

C-MOT requires only baselines and is runnable immediately; C-VAL adds one row to the same grid when the prototype is ready. Go/no-go on C-VAL: mid-July.

## 2. Requirements

A workload qualifies only if it satisfies all four:

- **R1 â€” Side-effectful tools.** Tool calls must mutate persistent environment state; otherwise idempotency and atomicity are unmeasurable.
- **R2 â€” Programmatic end-state verification.** Correctness must be decided by diffing environment state against a golden state, never by text similarity; a duplicate refund must be mechanically detectable.
- **R3 â€” Multi-step structure.** Tasks must require sequences of dependent tool calls, so that mid-sequence faults can leave partial states.
- **R4 â€” Tractable cost.** The full grid (Â§6) must run within a modest API budget and on commodity hardware.

## 3. Workload selection

| Candidate | R1 | R2 | R3 | R4 | Decision |
|---|---|---|---|---|---|
| Ï„Â²-bench (retail, airline) | yes â€” DB-backed mutations | yes â€” DB end-state evaluator | yes | yes | **Selected (primary)** |
| SWE-bench Verified (subset) | partial â€” repo edits | yes â€” unit tests | yes, long-horizon | costly | Optional secondary, post-submission |
| WebArena / OSWorld | yes | yes | yes | heavy infra; already covered under faults by Atomix | Rejected |
| GAIA / AgentBench | no persistent side effects | answer-matching | â€” | â€” | Rejected (fails R1/R2) |
| REALM-bench | planning constraints | constraint check | yes | yes | Cited; disruption scenarios may be borrowed |

Ï„Â²-bench is selected because it satisfies R1â€“R4 simultaneously, is community-maintained with a public leaderboard (our reliability numbers become directly comparable against published capability numbers on identical tasks), already defines the pass^k consistency metric, and ships an `experiments/` directory intended for research extensions, giving the fault layer an upstream-compatible home. Version is pinned at adoption time (the repository is actively evolving toward Ï„Â³). Reusing an established suite removes task-design bias: we did not author tasks our system happens to pass.

## 4. Fault model

**Injection point.** A proxy interposed at the tool-call boundary, below the agent and harness, above the environment. Read-only tools pass through; only state-mutating calls are indexed and eligible. The proxy writes every actual execution to an append-only side-effect ledger â€” including executions the agent never observed â€” which serves as ground truth for the audit. The agent transcript is never trusted for effect accounting.

**Fault classes.** F1â€“F5 mirror prior work (Atomix, arXiv:2602.14849) for comparability; F6 extends to the distributed setting.

| Class | Semantics | Property exposed |
|---|---|---|
| F1 crash-before-effect | call never reaches environment; error returned | basic retry handling |
| F2 crash-after-effect | effect lands; response lost | **idempotency** (naive retry â†’ duplicate) |
| F3 timeout-unknown | outcome ambiguous (effect lands or not, per schedule) | handling of uncertainty |
| F4 duplicate-delivery | identical request delivered twice | dedup (keys, harness- or env-side) |
| F5 agent-kill | process terminated after the call | atomicity, recovery from persisted state |
| F6 node-churn | worker disappears mid-call; another node retries | distributed exactly-once; fleet setting |

**Scheduling discipline â€” the methodological contribution.** Faults are never sampled at run time. A *schedule* is a frozen, named, versioned artifact mapping call indices to fault specs. Three generators: (a) *frozen-Bernoulli* â€” sampled once under a seed at rate fp âˆˆ {0, 0.1, 0.3}, then frozen (comparable to prior work's stress knob, but replayable); (b) *single-fault sweep* â€” systematic enumeration of one fault per (call index Ã— class), producing a per-position failure map no random sweep yields; (c) *targeted* â€” hand-placed schedules for known-hard patterns (fault inside a scatter-gather fan-in; kill mid-loop). Consequences: every episode is exactly replayable; every harness in the grid faces identical fault sequences, so outcome deltas attribute to the harness (paired design); failure cases are debuggable artifacts, not anecdotes. This discipline follows systematic distributed-systems testing methodology and is the primary differentiator from the Bernoulli-only injection in prior agent-reliability work.

## 5. Metrics

Per episode, derived from the substrate evaluator plus the ledger audit:

- **task_success** â€” substrate's end-state reward (golden-state match).
- **clean_success** *(headline)* â€” task_success âˆ§ zero duplicate effects âˆ§ zero unresolved partial effects. Success achieved while double-refunding a customer is not clean.
- **duplicate_effects** â€” count of semantic operations (tool + canonicalized mutating arguments) executed more than once; direct idempotency-violation count.
- **blind_effects** â€” effects that landed without the agent observing the response; latent world/agent-state divergence.
- **recovery** â€” for episodes containing F5/F6: whether the harness resumed and reached clean success; plus recovery latency.
- **cost** â€” tokens, USD, wall-clock; reported as overhead relative to the fp = 0 calibration of the same cell. Recovery that triples token spend is a finding, not noise.

Aggregates: clean-success rate with 95% Clopperâ€“Pearson intervals; pass^k (k = 4) over per-task trial groups using the unbiased estimator C(c,k)/C(n,k); Fisher's exact test for pairwise harness comparisons. The statistical protocol intentionally matches Atomix's, making results directly comparable.

## 6. Experimental protocol

Grid: {strong model, weak model} Ã— {react_bare, react_retry, langgraph_checkpoint, ours} Ã— fp âˆˆ {0, 0.1, 0.3} Ã— 3 seeds, N = 30 tasks per cell, Ï„Â²-retail first. The fp = 0 column calibrates capability and prices the harness's fault-free overhead. The headline figure plots clean success against fault intensity for all model Ã— harness pairs â€” directly rendering the good-LLM/bad-harness comparison. Wiring is validated on Ï„Â²'s `mock` domain at zero API cost before any paid runs.

## 7. Threats to validity

- **Model nondeterminism.** Mitigated by pass^k, multiple seeds, paired schedules; temperature pinned where the provider allows.
- **Simulator fidelity.** Ï„Â²'s mock APIs are simpler than production APIs (no server-side idempotency keys by default). We report both with and without environment-side dedup where relevant; this is conservative for C-MOT.
- **Substrate evaluator coupling.** Ï„Â²'s own evaluator may already fail tasks whose end state contains duplicates; the ledger adds attribution (which call, which fault) and catches effects invisible in the end state (overwrites, non-DB effects). Both are reported.
- **Infrastructure noise in agentic evals** (provider latency, rate limits) is documented and bounded by reporting wall-clock separately from token cost.
- **Fault realism.** Injection rates are stress knobs, not production base rates â€” stated explicitly, as in prior work.

## 8. Relation to prior art

Atomix (arXiv:2602.14849) instrumented Ï„-bench, WebArena, and OSWorld with per-call Bernoulli faults to evaluate its own runtime; ReliabilityBench and ToolMisuseBench established pass^k-style consistency and declarative fault plans respectively. None provides: deterministic schedule-controlled injection with systematic placement sweeps, a harness Ã— model grid isolating where reliability originates, recovery cost as a first-class metric, or fault classes exercising distributed/fleet deployments. Those four items constitute this benchmark's contribution; everything else is deliberately reused and cited.

## 9. Milestones

| Date | Output |
|---|---|
| Jun 17 | Wiring validated on Ï„Â² `mock` domain end-to-end (proxy + ledger + verdicts) |
| Jun 24 | retail baseline sweep at fp = 0 (calibration) |
| Jul 8 | Full C-MOT grid (baselines Ã— faults); violation evidence collected |
| Jul 14 | C-VAL go/no-go with supervisors based on prototype readiness |
| Jul 22 | Figures + benchmark section text (~1 page of 6) |
| Aug 4 | CIDR submission |
