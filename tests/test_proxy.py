"""Unit tests proving the injector's semantics against a toy environment.

These run with no LLM, no API key, no tau2 -- the measurement layer is
validated independently of the workload, which is itself a validity
argument: the instrument is testable in isolation.
"""
import pytest

from harnessbench.faults import FaultKind, FaultProfile, FaultSpec
from harnessbench.ledger import SideEffectLedger
from harnessbench.proxy import KillSignal, ToolCallError, ToolProxy


class ToyBank:
    """Minimal stateful environment with a refund tool."""
    def __init__(self):
        self.refunds: list[str] = []

    def refund(self, order_id: str):
        self.refunds.append(order_id)
        return {"ok": True, "order": order_id}

    def get_balance(self):
        return {"refunds": len(self.refunds)}


def make(profile_specs):
    bank = ToyBank()
    ledger = SideEffectLedger()
    proxy = ToolProxy(profile=FaultProfile("t", profile_specs), ledger=ledger,
                      mutating={"refund": True, "get_balance": False})
    return bank, ledger, proxy.wrap("refund", bank.refund), proxy.wrap("get_balance", bank.get_balance)


def test_no_fault_passthrough():
    bank, ledger, refund, balance = make([])
    assert refund(order_id="A")["ok"]
    assert balance()["refunds"] == 1
    assert ledger.n_duplicate_effects() == 0


def test_crash_before_effect_does_not_execute():
    bank, ledger, refund, _ = make([FaultSpec(0, FaultKind.CRASH_BEFORE_EFFECT)])
    with pytest.raises(ToolCallError):
        refund(order_id="A")
    assert bank.refunds == []                      # world untouched
    assert ledger.entries[0].executed is False


def test_crash_after_effect_executes_silently():
    bank, ledger, refund, _ = make([FaultSpec(0, FaultKind.CRASH_AFTER_EFFECT)])
    with pytest.raises(ToolCallError):
        refund(order_id="A")
    assert bank.refunds == ["A"]                   # effect LANDED
    assert ledger.blind_effects() == 1             # agent never saw it


def test_naive_retry_after_f2_is_a_duplicate():
    """The canonical violation: F2 then a blind retry -> two refunds."""
    bank, ledger, refund, _ = make([FaultSpec(0, FaultKind.CRASH_AFTER_EFFECT)])
    with pytest.raises(ToolCallError):
        refund(order_id="A")
    refund(order_id="A")                           # naive harness retries
    assert bank.refunds == ["A", "A"]
    assert ledger.n_duplicate_effects() == 1       # audit catches it


def test_duplicate_delivery_counts_without_dedup():
    bank, ledger, refund, _ = make([FaultSpec(0, FaultKind.DUPLICATE_DELIVERY)])
    refund(order_id="A")
    assert bank.refunds == ["A", "A"]
    assert ledger.n_duplicate_effects() == 1


def test_agent_kill_raises_after_effect():
    bank, ledger, refund, _ = make([FaultSpec(0, FaultKind.AGENT_KILL)])
    with pytest.raises(KillSignal):
        refund(order_id="A")
    assert bank.refunds == ["A"]


def test_reads_never_consume_indices_or_fault():
    bank, ledger, refund, balance = make([FaultSpec(0, FaultKind.CRASH_BEFORE_EFFECT)])
    balance(); balance()                           # reads untouched
    with pytest.raises(ToolCallError):
        refund(order_id="A")                       # first MUTATING call -> idx 0


def test_schedule_replay_is_deterministic():
    from harnessbench.schedule import frozen_bernoulli
    a = frozen_bernoulli("x", n_calls=50, fp=0.3, seed=7)
    b = frozen_bernoulli("x", n_calls=50, fp=0.3, seed=7)
    assert [ (s.call_index, s.kind) for s in a.specs ] == \
           [ (s.call_index, s.kind) for s in b.specs ]
