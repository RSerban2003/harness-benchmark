# Capability benchmarks ask whether the agent can do the task. ACIDBench asks whether the world is still correct when infrastructure misbehaves mid-task.

Reliability benchmark layer for agent harnesses. Measures **harness
properties** (idempotency, atomicity, recovery, cost under failure) —
not model capability — by layering deterministic fault injection and a
side-effect audit over an existing task suite (tau2-bench).

Full design rationale: [`docs/SPEC.md`](docs/SPEC.md).

## Layout
```
src/harnessbench/
  faults.py        fault taxonomy F1–F6 (mirrors Atomix F1–F5 + fleet churn)
  schedule.py      frozen, replayable fault schedules (the methodological core)
  proxy.py         tool-call interposition with exact fault semantics
  ledger.py        ground-truth side-effect ledger + duplicate/blind audits
  metrics.py       clean_success, pass^k, Clopper–Pearson CIs, cost
  run.py           grid runner (tau2 episode launch = next wiring task)
  adapters/tau2_adapter.py   integration contract with tau2-bench
configs/grid.yaml  the experiment grid (models × harnesses × fault rates)
schedules/         frozen schedule artifacts (versioned, replayable)
tests/             injector semantics proven against a toy environment
```

## Quickstart (today, no API keys)
```bash
pip install -e ".[dev]"
pytest tests/ -q          # 8 tests: fault semantics + schedule determinism
python -c "from harnessbench.schedule import frozen_bernoulli, save; \
  save(frozen_bernoulli('demo', 12, 0.3, seed=7), 'schedules/demo.yaml')"
```

## Wiring tasks (in order)
1. Install tau2-bench (`uv sync` in their repo), run their `mock` domain vanilla.
2. Interpose `ToolProxy` on the mock domain's tools (see adapter contract).
3. Verify mutating-tool name lists against the installed tau2 version.
4. Extract verdicts (tau2 reward + ledger audits) into `EpisodeResult`.
5. Subprocess kill/resume harness driver for F5.
6. Baselines: react_bare, react_retry, langgraph_checkpoint.
