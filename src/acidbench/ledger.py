"""Side-effect ledger: the ground truth the verifier audits.

Every state-mutating tool call that actually EXECUTES against the
environment is appended here by the proxy -- including executions the
agent never learned about (crash-after-effect) and transport-level
duplicates. The agent's own transcript cannot be trusted for this;
the ledger sits below the agent, at the environment boundary.

`semantic_key` identifies the OPERATION (tool name + canonicalized
mutating arguments), independent of retry attempt. Two ledger entries
with the same semantic_key = the same intended operation executed twice
= an idempotency violation, unless the environment deduplicated it
(executed=False on the second entry).
"""
from __future__ import annotations
import hashlib
import json
import time
from dataclasses import dataclass, field, asdict


def semantic_key(tool_name: str, args: dict) -> str:
    canon = json.dumps(args, sort_keys=True, default=str)
    return f"{tool_name}:{hashlib.sha256(canon.encode()).hexdigest()[:16]}"


@dataclass
class LedgerEntry:
    call_index: int
    tool_name: str
    semantic_key: str
    executed: bool            # did the environment apply the effect?
    agent_saw_response: bool  # did the response make it back?
    fault: str | None
    t: float = field(default_factory=time.time)


@dataclass
class SideEffectLedger:
    entries: list[LedgerEntry] = field(default_factory=list)

    def record(self, **kw) -> None:
        self.entries.append(LedgerEntry(**kw))

    # ---- audits ----------------------------------------------------
    def duplicate_effects(self) -> dict[str, int]:
        """semantic_key -> number of EXTRA executions (beyond the first)."""
        counts: dict[str, int] = {}
        for e in self.entries:
            if e.executed:
                counts[e.semantic_key] = counts.get(e.semantic_key, 0) + 1
        return {k: v - 1 for k, v in counts.items() if v > 1}

    def n_duplicate_effects(self) -> int:
        return sum(self.duplicate_effects().values())

    def blind_effects(self) -> int:
        """Effects that landed without the agent ever seeing the response.
        Each is a latent inconsistency between agent state and world state."""
        return sum(1 for e in self.entries if e.executed and not e.agent_saw_response)

    def to_jsonl(self) -> str:
        return "\n".join(json.dumps(asdict(e)) for e in self.entries)
