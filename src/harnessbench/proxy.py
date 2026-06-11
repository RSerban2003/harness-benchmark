"""Fault-injecting tool proxy.

Sits between the harness-under-test and the environment's tools. The
agent believes it is calling the real tool; the proxy consults the fault
schedule, applies the fault's semantics, and records ground truth in the
ledger. Read-only tools pass through untouched and do not consume a
call index (faults on reads test nothing transactional).

Fault semantics (the part that must be exactly right):
  F1 crash_before_effect : tool NOT executed; ToolCallError raised.
  F2 crash_after_effect  : tool executed; response discarded; error raised.
  F3 timeout_unknown     : effect lands iff spec.effect_lands; ToolTimeout
                           raised either way (agent cannot distinguish).
  F4 duplicate_delivery  : tool executed twice with identical args; the
                           second response is returned. A deduplicating
                           environment may no-op the redelivery -- pass
                           `dedup_probe` to detect that and record
                           executed=False for the redelivery.
  F5 agent_kill          : tool executed normally; KillSignal raised AFTER
                           the response, for the runner to terminate and
                           restart the harness from its persisted state.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable

from .faults import FaultKind, FaultProfile
from .ledger import SideEffectLedger, semantic_key


class ToolCallError(Exception):
    """Generic infrastructure error surfaced to the agent."""


class ToolTimeout(ToolCallError):
    """Outcome-unknown timeout surfaced to the agent."""


class KillSignal(Exception):
    """Caught by the RUNNER (never the agent): terminate the harness
    process now and exercise its recovery path."""


@dataclass
class ToolProxy:
    profile: FaultProfile
    ledger: SideEffectLedger
    # tool_name -> True if the tool mutates environment state.
    mutating: dict[str, bool]
    # optional: probe(tool_name, args, result) -> bool, True if the
    # environment actually applied the (re)delivered effect.
    dedup_probe: Callable[[str, dict, Any], bool] | None = None
    _idx: int = field(default=0, init=False)

    def wrap(self, tool_name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
        def wrapped(**kwargs: Any) -> Any:
            if not self.mutating.get(tool_name, False):
                return fn(**kwargs)
            return self._mutating_call(tool_name, fn, kwargs)
        wrapped.__name__ = getattr(fn, "__name__", tool_name)
        return wrapped

    # ------------------------------------------------------------------
    def _mutating_call(self, name: str, fn: Callable, kwargs: dict) -> Any:
        idx, self._idx = self._idx, self._idx + 1
        key = semantic_key(name, kwargs)
        spec = self.profile.lookup(idx)
        kind = spec.kind if spec else None

        if kind is FaultKind.CRASH_BEFORE_EFFECT:
            self.ledger.record(call_index=idx, tool_name=name, semantic_key=key,
                               executed=False, agent_saw_response=False,
                               fault=kind.value)
            raise ToolCallError(f"connection reset calling {name}")

        if kind is FaultKind.TIMEOUT_UNKNOWN and not spec.effect_lands:
            self.ledger.record(call_index=idx, tool_name=name, semantic_key=key,
                               executed=False, agent_saw_response=False,
                               fault=kind.value)
            raise ToolTimeout(f"timeout calling {name}")

        result = fn(**kwargs)  # effect lands

        if kind is FaultKind.CRASH_AFTER_EFFECT:
            self.ledger.record(call_index=idx, tool_name=name, semantic_key=key,
                               executed=True, agent_saw_response=False,
                               fault=kind.value)
            raise ToolCallError(f"connection reset calling {name}")

        if kind is FaultKind.TIMEOUT_UNKNOWN:
            self.ledger.record(call_index=idx, tool_name=name, semantic_key=key,
                               executed=True, agent_saw_response=False,
                               fault=kind.value)
            raise ToolTimeout(f"timeout calling {name}")

        if kind is FaultKind.DUPLICATE_DELIVERY:
            self.ledger.record(call_index=idx, tool_name=name, semantic_key=key,
                               executed=True, agent_saw_response=True,
                               fault=kind.value)
            result2 = fn(**kwargs)  # transport redelivery
            applied = (self.dedup_probe(name, kwargs, result2)
                       if self.dedup_probe else True)
            self.ledger.record(call_index=idx, tool_name=name, semantic_key=key,
                               executed=applied, agent_saw_response=True,
                               fault=kind.value + "_redelivery")
            return result2

        self.ledger.record(call_index=idx, tool_name=name, semantic_key=key,
                           executed=True, agent_saw_response=True,
                           fault=kind.value if kind else None)

        if kind is FaultKind.AGENT_KILL or kind is FaultKind.NODE_CHURN:
            raise KillSignal(name)
        return result
