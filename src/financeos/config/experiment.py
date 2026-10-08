"""Experiment configs: model + grid / variants / policies / ablation sections (spec section 12)."""

from __future__ import annotations

import copy
import dataclasses
import itertools
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from financeos.config.loader import deep_merge, load_raw
from financeos.config.schema import ConfigError, ModelConfig, PolicySpec, build, hints

Scalar = bool | int | float | str
Grid = dict[str, tuple[Scalar, ...]]

EXPERIMENT_KEYS = ("grid", "variants", "policies", "report_costs", "channels_to_ablate", "cells",
                   "experiment", "stress_rows")
AblationChannel = Literal[
    "ai_correlation", "housing", "firesale", "clearing", "run"
]  # spec section 8
CostName = Literal["accuracy_loss", "credit_supply_change"]


@dataclass(frozen=True)
class GridCell:
    """One fully validated cell. ``params`` holds the grid keys exactly as written in the config."""

    index: int
    params: dict[str, Scalar]
    config: ModelConfig

    @property
    def cell_id(self) -> str:
        return "|".join(f"{k}={v!r}" for k, v in self.params.items()) or "base"


@dataclass(frozen=True)
class Variant:
    """Robustness variant: model overrides (deep-merged on the experiment model) plus optional sweep.
    diagnostic_of: name of an earlier variant whose runs this variant's diagnostics are computed from (no runs
    of its own; `experiments.pdpilot`, ADR-0060 pt 10), None for a variant that runs."""

    name: str
    overrides: dict[str, Any]
    sweep: Grid
    config: ModelConfig
    raw: dict[str, Any] = field(repr=False, compare=False)
    diagnostic_of: str | None = None


@dataclass(frozen=True)
class BootstrapSettings:
    """Percentile-bootstrap settings of the cell summaries (ADR-0041 pt 4): resamples >= 1, seed >= 0."""

    resamples: int
    seed: int

    def __post_init__(self) -> None:
        if self.resamples < 1 or self.seed < 0:
            raise ConfigError(f"bootstrap: resamples must be >= 1 and seed >= 0, got {self.resamples}, "
                              f"{self.seed}")


@dataclass(frozen=True)
class ApplicantSettings:
    """Common synthetic applicant set of the MC index (ADR-0042 pt 4, G103): m >= 2 applicants, seed >= 0."""

    m: int
    seed: int

    def __post_init__(self) -> None:
        if self.m < 2 or self.seed < 0:
            raise ConfigError(f"mc_applicants: m must be >= 2 and seed >= 0, got {self.m}, {self.seed}")


@dataclass(frozen=True)
class RunSettings:
    """`experiment:` section read by the experiment CLI (spec 12, ADR-0045 pt 3). No defaults.

    run_id: output directory name under results/; role: pilot / confirmatory / exploratory (seed registry
    rules, ADR-0045 pt 4); label: carried by every output row; seed_start: seeds = seed_start ... seed_start +
    seeds - 1; network_seed: one band for every cell; unsourced: keys whose values have no source (labelled in
    every output)."""

    run_id: str
    role: Literal["pilot", "confirmatory", "exploratory"]
    label: str
    seed_start: int
    network_seed: int
    bootstrap: BootstrapSettings
    mc_applicants: ApplicantSettings
    unsourced: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.run_id or any(c in self.run_id for c in "/\\ ") or self.run_id.startswith("."):
            raise ConfigError(f"experiment.run_id must be a plain directory name, got {self.run_id!r}")
        if not self.label:
            raise ConfigError("experiment.label must not be empty")
        if self.seed_start < 0 or self.network_seed < 0:
            raise ConfigError("experiment.seed_start and network_seed must be >= 0")
        for key in self.unsourced:
            resolve_key(key)  # unknown keys are errors

    def seeds(self, n: int) -> tuple[int, ...]:
        """The run's seed list for `n` seeds (`ModelConfig.seeds`)."""
        return tuple(range(self.seed_start, self.seed_start + n))


@dataclass(frozen=True)
class RowLevel:
    """One level of a stress-row dimension (ADR-0050 pt 2): a label and the parameters it sets (one or more
    keys, e.g. both loan segments)."""

    label: Scalar
    params: dict[str, Scalar]


@dataclass(frozen=True)
class RowDimension:
    """A stress-row dimension: levels from the base (index 0, equal to the model's values) to the most
    severe."""

    name: str
    levels: tuple[RowLevel, ...]


@dataclass(frozen=True)
class ExperimentConfig:
    model: ModelConfig
    grid: Grid
    variants: tuple[Variant, ...]
    policies: tuple[PolicySpec, ...]
    report_costs: tuple[CostName, ...]
    channels_to_ablate: tuple[AblationChannel, ...]
    cells: tuple[GridCell, ...]  # explicit cells (ablations); empty if none
    chain: tuple[Path, ...]  # extends chain, root first
    raw: dict[str, Any] = field(repr=False, compare=False)  # merged mapping, for manifests
    model_raw: dict[str, Any] = field(repr=False, compare=False)
    settings: RunSettings | None = None  # `experiment:` section (CLI runs only, ADR-0045)
    stress_rows: tuple[RowDimension, ...] = ()  # `stress_rows:` section (ADR-0050); crossed with the grid


# --- grid keys -----------------------------------------------------------------------------------


def _is_section(tp: Any) -> bool:
    return dataclasses.is_dataclass(tp) and isinstance(tp, type)


def _leaf_paths(cls: type, prefix: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    out: list[tuple[str, ...]] = []
    for name, tp in hints(cls).items():
        if _is_section(tp):
            out.extend(_leaf_paths(tp, (*prefix, name)))
        else:
            out.append((*prefix, name))
    return out


def resolve_key(key: str, root: type = ModelConfig) -> tuple[str, ...]:
    """Resolve a grid key to a field path: dotted path, top-level name, or unique nested field name."""
    if not isinstance(key, str) or not key:
        raise ConfigError(f"grid key must be a non-empty string, got {key!r}")
    parts = tuple(key.split("."))
    if len(parts) == 1 and parts[0] not in hints(root):
        matches = [p for p in _leaf_paths(root) if p[-1] == key]
        if not matches:
            raise ConfigError(f"unknown parameter {key!r}")
        if len(matches) > 1:
            raise ConfigError(
                f"ambiguous parameter {key!r}: {['.'.join(m) for m in matches]}; use a dotted path"
            )
        return matches[0]
    tp: Any = root
    for i, part in enumerate(parts):
        if not _is_section(tp) or part not in hints(tp):
            raise ConfigError(f"unknown parameter {key!r} (no field {'.'.join(parts[: i + 1])!r})")
        tp = hints(tp)[part]
    if _is_section(tp):
        raise ConfigError(f"{key!r} is a section, not a scalar parameter")
    return parts


def _set_path(data: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    node = data
    for part in path[:-1]:
        child = node.get(part)
        if not isinstance(child, dict):
            child = {}
            node[part] = child
        node = child
    node[path[-1]] = value


def _parse_grid(value: Any, where: str) -> Grid:
    if not isinstance(value, Mapping):
        raise ConfigError(f"{where}: expected a mapping of parameter -> list of values")
    grid: Grid = {}
    targets: dict[tuple[str, ...], str] = {}
    for key, values in value.items():
        try:
            path = resolve_key(key)
        except ConfigError as exc:
            raise ConfigError(f"{where}: {exc}") from None
        if path in targets:
            raise ConfigError(f"{where}: {key!r} and {targets[path]!r} set the same parameter")
        targets[path] = key
        if not isinstance(values, list):
            raise ConfigError(
                f"{where}.{key}: expected a list of values, got {type(values).__name__}"
            )
        if not values:
            raise ConfigError(f"{where}.{key}: list must not be empty")
        for v in values:
            if not isinstance(v, bool | int | float | str):
                raise ConfigError(f"{where}.{key}: values must be scalars, got {v!r}")
        if len({(type(v), v) for v in values}) != len(values):
            raise ConfigError(f"{where}.{key}: duplicate values {values}")
        grid[key] = tuple(values)
    return grid


def _build_cell(
    model_raw: Mapping[str, Any], params: Mapping[str, Scalar], index: int, where: str
) -> GridCell:
    data = copy.deepcopy(dict(model_raw))
    for key, value in params.items():
        _set_path(data, resolve_key(key), value)
    try:
        config = build(ModelConfig, data)
    except ConfigError as exc:
        raise ConfigError(f"{where} {dict(params)}: {exc}") from None
    return GridCell(index=index, params=dict(params), config=config)


def _expand(model_raw: Mapping[str, Any], grid: Grid, where: str) -> list[GridCell]:
    keys = list(grid)
    combos = itertools.product(*(grid[k] for k in keys))  # last key varies fastest
    return [
        _build_cell(model_raw, dict(zip(keys, c, strict=True)), i, where)
        for i, c in enumerate(combos)
    ]


def expand_grid(cfg: ExperimentConfig) -> list[GridCell]:
    """Cartesian cells of ``cfg.grid`` in file order; a single base cell if there is no grid."""
    return _expand(cfg.model_raw, cfg.grid, "grid cell")


def expand_cells(cfg: ExperimentConfig) -> list[GridCell]:
    """The cells a run executes: the grid, crossed with the stress rows if the config has them (ADR-0050 pt 2;
    grid keys first, then the row dimensions in file order, the last varying fastest). A cell's params are the
    grid values and the level labels; its config carries every value the levels set."""
    if not cfg.stress_rows:
        return expand_grid(cfg)
    keys = list(cfg.grid)
    out: list[GridCell] = []
    combos = itertools.product(*(cfg.grid[k] for k in keys))
    for g in combos:
        gp = dict(zip(keys, g, strict=True))
        for levels in itertools.product(*(d.levels for d in cfg.stress_rows)):
            setp: dict[str, Scalar] = dict(gp)
            for lev in levels:
                setp.update(lev.params)
            cell = _build_cell(cfg.model_raw, setp, len(out), "stress-row cell")
            shown = {**gp, **{d.name: lev.label for d, lev in zip(cfg.stress_rows, levels, strict=True)}}
            out.append(GridCell(index=cell.index, params=shown, config=cell.config))
    return out


def row_index(cfg: ExperimentConfig, params: Mapping[str, Any]) -> tuple[int, ...]:
    """Level indices (0 = base) of a stress-row cell's params, in the dimension order of the config."""
    return tuple([lev.label for lev in d.levels].index(params[d.name]) for d in cfg.stress_rows)


def _get_path(data: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    node: Any = data
    for part in path:
        node = node[part]
    return node


def _parse_stress_rows(value: Any, model_raw: Mapping[str, Any], grid: Grid) -> tuple[RowDimension, ...]:
    if not isinstance(value, Mapping) or not value:
        raise ConfigError("stress_rows: expected a non-empty mapping of dimension -> list of levels")
    taken: dict[tuple[str, ...], str] = {resolve_key(k): f"grid key {k!r}" for k in grid}
    dims: list[RowDimension] = []
    for name, levels in value.items():
        where = f"stress_rows.{name}"
        if not isinstance(name, str) or not name or name in grid:
            raise ConfigError(f"{where}: dimension names must be non-empty and differ from the grid keys")
        if not isinstance(levels, list) or not levels:
            raise ConfigError(f"{where}: expected a non-empty list of levels")
        parsed: list[RowLevel] = []
        keys: tuple[tuple[str, ...], ...] | None = None
        for i, lev in enumerate(levels):
            w = f"{where}[{i}]"
            if not isinstance(lev, Mapping) or set(lev) != {"label", "set"}:
                raise ConfigError(f"{w}: a level is a mapping with exactly the keys 'label' and 'set'")
            label = lev["label"]
            if not isinstance(label, bool | int | float | str):
                raise ConfigError(f"{w}.label: must be a scalar")
            params = _parse_cell(lev["set"], f"{w}.set") if isinstance(lev["set"], Mapping) and lev["set"] \
                else None
            if params is None:
                raise ConfigError(f"{w}.set: expected a non-empty mapping of parameter -> value")
            paths = tuple(sorted(resolve_key(k) for k in params))
            if keys is None:
                keys = paths
            elif paths != keys:
                raise ConfigError(f"{w}.set: every level of {name!r} must set the same parameters")
            if i == 0:
                for k, v in params.items():
                    base = _get_path(model_raw, resolve_key(k))
                    if base != v:
                        raise ConfigError(f"{w}: level 0 must equal the model's value ({k} = {base!r}, "
                                          f"level sets {v!r}); the base row vector is the model as "
                                          "configured")
            parsed.append(RowLevel(label=label, params=params))
        if len({(type(x.label), x.label) for x in parsed}) != len(parsed):
            raise ConfigError(f"{where}: duplicate level labels")
        assert keys is not None
        for path in keys:
            if path in taken:
                raise ConfigError(f"{where}: {'.'.join(path)} is already set by {taken[path]}")
            taken[path] = f"stress_rows.{name}"
        dims.append(RowDimension(name=name, levels=tuple(parsed)))
    return tuple(dims)


def expand_variant(cfg: ExperimentConfig, variant: Variant) -> list[GridCell]:
    """Cells of a robustness variant: its overrides, crossed with its ``sweep`` (if any)."""
    return _expand(variant.raw, variant.sweep, f"variant {variant.name!r} cell")


# --- experiment sections -------------------------------------------------------------------------


def _parse_variants(value: Any, model_raw: dict[str, Any]) -> tuple[Variant, ...]:
    if not isinstance(value, list):
        raise ConfigError("variants: expected a list")
    out: list[Variant] = []
    for i, item in enumerate(value):
        where = f"variants[{i}]"
        if not isinstance(item, Mapping):
            raise ConfigError(f"{where}: expected a mapping")
        overrides = dict(item)
        name = overrides.pop("name", None)
        if not isinstance(name, str) or not name:
            raise ConfigError(f"{where}: missing required key 'name' (non-empty string)")
        where = f"variants[{i}] ({name})"
        if name in {v.name for v in out}:
            raise ConfigError(f"{where}: duplicate variant name")
        sweep = (
            _parse_grid(overrides.pop("sweep"), f"{where}.sweep") if "sweep" in overrides else {}
        )
        parent = overrides.pop("diagnostic_of", None)
        if parent is not None and (not isinstance(parent, str)
                                   or parent not in {v.name for v in out if v.diagnostic_of is None}):
            raise ConfigError(f"{where}: diagnostic_of must name an earlier variant that runs, "
                              f"got {parent!r}")
        raw = deep_merge(model_raw, overrides)
        try:
            config = build(ModelConfig, raw)
        except ConfigError as exc:
            raise ConfigError(f"{where}: {exc}") from None
        variant = Variant(name=name, overrides=overrides, sweep=sweep, config=config, raw=raw,
                          diagnostic_of=parent)
        _expand(raw, sweep, f"{where} sweep cell")  # validate every sweep cell now
        out.append(variant)
    return tuple(out)


def _unique(items: tuple[Any, ...], where: str) -> tuple[Any, ...]:
    if len(set(items)) != len(items):
        raise ConfigError(f"{where}: duplicate entries {list(items)}")
    return items


def load_config(path: str | Path) -> ExperimentConfig:
    """Load, merge and fully validate an experiment config (including every grid/variant cell)."""
    raw = load_raw(path)
    name = raw.chain[-1].name
    try:
        data = raw.data
        model_raw = {k: v for k, v in data.items() if k not in EXPERIMENT_KEYS}
        model = build(ModelConfig, model_raw)
        grid = _parse_grid(data["grid"], "grid") if "grid" in data else {}
        variants = _parse_variants(data["variants"], model_raw) if "variants" in data else ()
        policies = build(tuple[PolicySpec, ...], data.get("policies", []), "policies")
        report_costs = _unique(
            build(tuple[CostName, ...], data.get("report_costs", []), "report_costs"),
            "report_costs",
        )
        channels = _unique(
            build(
                tuple[AblationChannel, ...],
                data.get("channels_to_ablate", []),
                "channels_to_ablate",
            ),
            "channels_to_ablate",
        )
        cells_raw = data.get("cells", [])
        if not isinstance(cells_raw, list):
            raise ConfigError("cells: expected a list of parameter mappings")
        cells = tuple(
            _build_cell(model_raw, _parse_cell(c, f"cells[{i}]"), i, f"cells[{i}]")
            for i, c in enumerate(cells_raw)
        )
        settings = (build(RunSettings, data["experiment"], "experiment") if "experiment" in data else None)
        stress = (_parse_stress_rows(data["stress_rows"], model_raw, grid) if "stress_rows" in data else ())
        cfg = ExperimentConfig(
            model=model,
            grid=grid,
            variants=variants,
            policies=policies,
            report_costs=report_costs,
            channels_to_ablate=channels,
            cells=cells,
            chain=raw.chain,
            raw=data,
            model_raw=model_raw,
            settings=settings,
            stress_rows=stress,
        )
        expand_cells(cfg)  # validate every grid (and stress-row) cell at load time
    except ConfigError as exc:
        raise ConfigError(f"{name}: {exc}") from None
    return cfg


def _parse_cell(value: Any, where: str) -> dict[str, Scalar]:
    grid = _parse_grid(
        {k: [v] for k, v in value.items()} if isinstance(value, Mapping) else value, where
    )
    return {k: v[0] for k, v in grid.items()}
