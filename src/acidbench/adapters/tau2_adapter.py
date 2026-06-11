"""tau2-bench integration (the next concrete wiring task).

tau2-bench (sierra-research/tau2-bench, package `tau2`) provides:
  - domains (mock, airline, retail, telecom), each declaring a policy,
    a tool set, tasks, and a DB-backed environment;
  - a user simulator; an agent interface; an end-state evaluator (reward);
  - CLI: `tau2 run --domain retail --agent-llm <m> --user-llm <m> ...`;
  - an `experiments/` directory explicitly intended for research
    extensions -- the upstream-friendly home for this adapter.

Integration contract (3 attachment points, in order of work):

1. TOOL INTERPOSITION. tau2 registers domain tools on the environment.
   Wrap each registered tool callable with ToolProxy.wrap(name, fn)
   before the episode starts. Mark mutating vs read-only per domain
   (MUTATING_TOOLS below; verify against the domain's tool definitions
   -- names must match the installed tau2 version EXACTLY).

2. VERDICT EXTRACTION. After the episode, read tau2's reward (end-state
   match) -> EpisodeResult.task_success; read the ledger audits ->
   n_duplicate_effects, n_blind_effects.
   NOTE on duplicates: tau2's own evaluator may already fail a task whose
   end state contains a duplicate row -- that is fine; the ledger ADDS
   attribution (which call, which fault) and catches duplicates that are
   invisible in the end state (e.g. idempotent-looking overwrites,
   non-DB effects).

3. KILL/RESUME. For F5: run the harness in a subprocess; on KillSignal,
   terminate it and restart pointing at the same episode state. Harnesses
   without persistence simply fail -- that IS the measurement.

Start with `--domain mock` to validate the wiring end-to-end at zero
API cost, then move to retail.
"""
# Candidate mutating-tool lists -- VERIFY against the installed tau2
# version before first run (tool names drift between releases):
MUTATING_TOOLS = {
    "retail": [
        "cancel_pending_order", "exchange_delivered_order_items",
        "modify_pending_order_address", "modify_pending_order_items",
        "modify_pending_order_payment", "modify_user_address",
        "return_delivered_order_items",
    ],
    "airline": [
        "book_reservation", "cancel_reservation", "update_reservation_flights",
        "update_reservation_baggages", "update_reservation_passengers",
        "send_certificate",
    ],
}
