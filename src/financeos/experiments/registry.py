"""Seed registry (ADR-0045 pt 4): seed blocks used outside the confirmatory run.

`experiments/seed_registry.yaml` lists blocks {name, role, start, count}. Pilot and exploratory runs must use
seeds inside a registered block of their role; a confirmatory run must not touch any registered seed (pre-
registration: "pilot seeds never reused"; `metrics.inference.p2_decision` gets the registered pilot seeds).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml

from financeos.provenance import REPO_ROOT

REGISTRY = REPO_ROOT / "experiments" / "seed_registry.yaml"
ROLES = ("pilot", "exploratory", "size_check")


class SeedRegistryError(ValueError):
    """A run's seeds break the registry rules (ADR-0045 pt 4)."""


@dataclass(frozen=True)
class SeedBlock:
    name: str
    role: str
    start: int
    count: int

    @property
    def seeds(self) -> range:
        return range(self.start, self.start + self.count)


def load_registry(path: str | Path = REGISTRY) -> tuple[SeedBlock, ...]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"blocks"} or not isinstance(data["blocks"], list):
        raise SeedRegistryError("seed registry must be a mapping with one key 'blocks' (a list)")
    out = []
    for i, b in enumerate(data["blocks"]):
        if not isinstance(b, dict) or set(b) != {"name", "role", "start", "count"}:
            raise SeedRegistryError(f"blocks[{i}]: keys must be name, role, start, count")
        if b["role"] not in ROLES:
            raise SeedRegistryError(f"blocks[{i}]: role must be one of {ROLES}")
        if any(isinstance(b[k], bool) or not isinstance(b[k], int) or b[k] < 0 for k in ("start", "count")):
            raise SeedRegistryError(f"blocks[{i}]: start and count must be non-negative integers")
        out.append(SeedBlock(name=str(b["name"]), role=str(b["role"]), start=b["start"], count=b["count"]))
    if len({b.name for b in out}) != len(out):
        raise SeedRegistryError("block names must be unique")
    return tuple(out)


def check_seeds(role: str, seeds: Sequence[int], blocks: Sequence[SeedBlock]) -> None:
    """Raise SeedRegistryError unless `seeds` obey the registry rule for `role`."""
    s = set(int(x) for x in seeds)
    if role == "confirmatory":
        for b in blocks:
            hit = sorted(s & set(b.seeds))
            if hit:
                raise SeedRegistryError(
                    f"confirmatory seeds overlap registered block {b.name!r} ({b.role}): {hit[:5]}"
                )
        return
    if not any(s <= set(b.seeds) for b in blocks if b.role == role):
        raise SeedRegistryError(
            f"{role} seeds {min(s)}..{max(s)} are not inside one registered {role} block "
            "(experiments/seed_registry.yaml)"
        )


def check_bootstrap_seed(seed: int, blocks: Sequence[SeedBlock]) -> None:
    """G129 (ADR-0061 pt 5): the bootstrap stream SeedSequence(seed, spawn_key=(k,)) must not share a seed
    with any run's streams (2.1: default_rng(seed); AI signal (1,); PD level draws (2,)), so a bootstrap seed
    inside a registered run-seed block is refused."""
    for b in blocks:
        if int(seed) in b.seeds:
            raise SeedRegistryError(f"bootstrap seed {seed} lies in registered run-seed block {b.name!r} "
                                    f"({b.start}..{b.start + b.count - 1}); choose one outside every block "
                                    "(G129)")


def pilot_seeds(blocks: Sequence[SeedBlock]) -> tuple[int, ...]:
    """Every registered seed (any role): the set a confirmatory P2 decision must refuse."""
    return tuple(sorted({s for b in blocks for s in b.seeds}))
