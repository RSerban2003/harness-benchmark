"""Grid runner skeleton.

Iterates configs/grid.yaml cells -> for each (domain, harness, model,
profile family, seed): generate-or-load the frozen schedule, launch the
episode through the tau2 adapter, collect EpisodeResult, append JSONL.
Episode launch is the tau2 wiring task; everything around it is done.
"""
from __future__ import annotations
import json
from pathlib import Path

import yaml

from .metrics import CellSummary


def main(config_path: str = "configs/grid.yaml", out: str = "results.jsonl") -> None:
    cfg = yaml.safe_load(Path(config_path).read_text())
    print(f"grid: {cfg['domains']} x {cfg['harnesses']} x {cfg['models']} "
          f"x fp={cfg['fault_rates']} x N={cfg['n_per_cell']}")
    raise NotImplementedError("wire tau2 episode launch (adapters/tau2_adapter.py)")


if __name__ == "__main__":
    main()
