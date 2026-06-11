"""Episode verdicts and aggregate metrics.

Verdict semantics: `task_success` is the substrate's own reward (did the
end state match the golden state). `clean_success` strengthens it with
the ledger audit -- success AND zero duplicate effects AND zero blind
inconsistencies. A harness that completes the task by accident while
double-refunding the customer is NOT clean. clean_success is the paper's
headline metric.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from math import comb
from scipy.stats import beta


@dataclass
class EpisodeResult:
    task_id: str
    harness: str
    model: str
    profile: str
    task_success: bool          # substrate reward (end-state match)
    n_duplicate_effects: int    # ledger audit
    n_blind_effects: int        # effect landed, agent never saw response
    was_killed: bool            # an F5/F6 fault fired
    recovered: bool             # killed AND still task_success
    tokens_in: int = 0
    tokens_out: int = 0
    wall_clock_s: float = 0.0
    usd: float = 0.0

    @property
    def clean_success(self) -> bool:
        return self.task_success and self.n_duplicate_effects == 0


def pass_hat_k(n: int, c: int, k: int) -> float:
    """Unbiased estimator of pass^k (all k of k i.i.d. trials succeed),
    from n trials with c successes: C(c,k)/C(n,k). Per tau-bench."""
    if k > n:
        raise ValueError("k > n")
    if c < k:
        return 0.0
    return comb(c, k) / comb(n, k)


def clopper_pearson(successes: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact binomial CI. Matches the statistical protocol of prior work."""
    lo = 0.0 if successes == 0 else beta.ppf(alpha / 2, successes, n - successes + 1)
    hi = 1.0 if successes == n else beta.ppf(1 - alpha / 2, successes + 1, n - successes)
    return float(lo), float(hi)


@dataclass
class CellSummary:
    """Aggregate over one grid cell (harness x model x fault profile family)."""
    results: list[EpisodeResult] = field(default_factory=list)

    def summary(self, k: int = 4) -> dict:
        n = len(self.results)
        if n == 0:
            return {}
        succ = sum(r.task_success for r in self.results)
        clean = sum(r.clean_success for r in self.results)
        killed = [r for r in self.results if r.was_killed]
        base = {
            "n": n,
            "task_success": succ / n,
            "clean_success": clean / n,
            "clean_success_ci95": clopper_pearson(clean, n),
            "duplicate_effects_per_episode":
                sum(r.n_duplicate_effects for r in self.results) / n,
            "blind_effects_per_episode":
                sum(r.n_blind_effects for r in self.results) / n,
            "recovery_rate":
                (sum(r.recovered for r in killed) / len(killed)) if killed else None,
            "mean_tokens": sum(r.tokens_in + r.tokens_out for r in self.results) / n,
            "mean_usd": sum(r.usd for r in self.results) / n,
            "mean_wall_clock_s": sum(r.wall_clock_s for r in self.results) / n,
        }
        # pass^k over per-task trial groups
        by_task: dict[str, list[bool]] = {}
        for r in self.results:
            by_task.setdefault(r.task_id, []).append(r.clean_success)
        ks = [pass_hat_k(len(v), sum(v), k) for v in by_task.values() if len(v) >= k]
        base[f"pass_hat_{k}"] = sum(ks) / len(ks) if ks else None
        return base
