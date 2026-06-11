"""Fault taxonomy.

Each fault models a concrete infrastructure failure at the tool-call
boundary. F1-F5 mirror the classes used in prior work (Atomix, arXiv
2602.14849) for comparability; F6 extends to distributed/fleet settings
that single-process systems cannot exercise.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum


class FaultKind(str, Enum):
    # Tool call never reaches the environment. Agent sees an error.
    # Safe to retry; tests basic retry logic.
    CRASH_BEFORE_EFFECT = "F1_crash_before_effect"

    # Tool call EXECUTES (side effect lands), but the response is lost
    # before the agent/harness records it. The killer case: a naive
    # retry duplicates the side effect. Tests idempotency.
    CRASH_AFTER_EFFECT = "F2_crash_after_effect"

    # Call outcome unknown: response delayed past the harness timeout.
    # The effect may or may not have landed (configurable). Tests
    # handling of ambiguity.
    TIMEOUT_UNKNOWN = "F3_timeout_unknown"

    # The same request is delivered to the environment twice (at-least-
    # once transport). Tests environment-side / harness-side dedup.
    DUPLICATE_DELIVERY = "F4_duplicate_delivery"

    # The agent process is killed mid-episode after this call returns.
    # The harness must resume from persisted state. Tests atomicity of
    # multi-step sequences and recoverability.
    AGENT_KILL = "F5_agent_kill"

    # A worker node disappears mid-call and a different node retries the
    # in-flight work (fleet churn: laptop sleeps, network partition).
    # Composite of F2 + relocation. Only meaningful for distributed
    # harnesses; single-process harnesses treat it as F2.
    NODE_CHURN = "F6_node_churn"


@dataclass(frozen=True)
class FaultSpec:
    """One scheduled fault: applies to the Nth state-mutating tool call."""
    call_index: int                 # 0-based index over MUTATING calls only
    kind: FaultKind
    effect_lands: bool = True      # for F3: did the effect land despite timeout?
    note: str = ""


@dataclass
class FaultProfile:
    """A named set of fault specs for one episode."""
    name: str
    specs: list[FaultSpec] = field(default_factory=list)

    def lookup(self, call_index: int) -> FaultSpec | None:
        for s in self.specs:
            if s.call_index == call_index:
                return s
        return None
