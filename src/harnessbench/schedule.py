"""Deterministic, replayable fault schedules.

Design decision (core differentiation vs. Bernoulli-only injection in prior
work): a schedule is a frozen artifact. Sampling happens ONCE, offline,
under a named seed; the run consumes the frozen schedule. Consequences:
  1. Every episode is exactly replayable (debuggable failures).
  2. Paired comparisons: every harness in the grid faces the IDENTICAL
     fault sequence, so outcome deltas attribute to the harness.
  3. Systematic exploration: enumerate fault placements instead of
     sampling them (single-fault sweep over call indices), in the spirit
     of systematic concurrency testing.
"""
from __future__ import annotations
import random
import yaml
from dataclasses import asdict
from pathlib import Path

from .faults import FaultKind, FaultProfile, FaultSpec

INJECTABLE = [
    FaultKind.CRASH_BEFORE_EFFECT,
    FaultKind.CRASH_AFTER_EFFECT,
    FaultKind.TIMEOUT_UNKNOWN,
    FaultKind.DUPLICATE_DELIVERY,
]


def frozen_bernoulli(name: str, n_calls: int, fp: float, seed: int,
                     kinds: list[FaultKind] | None = None) -> FaultProfile:
    """Sample a Bernoulli(fp) fault per call ONCE under `seed`, freeze it.

    Comparable to prior work's stress knob, but replayable.
    """
    rng = random.Random(seed)
    kinds = kinds or INJECTABLE
    specs = [
        FaultSpec(call_index=i, kind=rng.choice(kinds))
        for i in range(n_calls) if rng.random() < fp
    ]
    return FaultProfile(name=f"{name}_fp{fp}_seed{seed}", specs=specs)


def single_fault_sweep(name: str, n_calls: int,
                       kinds: list[FaultKind] | None = None) -> list[FaultProfile]:
    """Systematic enumeration: one profile per (call_index, kind) pair.

    |profiles| = n_calls * |kinds|. Localizes exactly WHERE in a workflow
    each harness breaks -- the per-position failure map no random sweep
    can produce.
    """
    kinds = kinds or INJECTABLE
    return [
        FaultProfile(name=f"{name}_i{i}_{k.value}",
                     specs=[FaultSpec(call_index=i, kind=k)])
        for i in range(n_calls) for k in kinds
    ]


def save(profile: FaultProfile, path: str | Path) -> None:
    data = {"name": profile.name,
            "specs": [asdict(s) | {"kind": s.kind.value} for s in profile.specs]}
    Path(path).write_text(yaml.safe_dump(data, sort_keys=False))


def load(path: str | Path) -> FaultProfile:
    data = yaml.safe_load(Path(path).read_text())
    specs = [FaultSpec(call_index=s["call_index"], kind=FaultKind(s["kind"]),
                       effect_lands=s.get("effect_lands", True),
                       note=s.get("note", ""))
             for s in data["specs"]]
    return FaultProfile(name=data["name"], specs=specs)
