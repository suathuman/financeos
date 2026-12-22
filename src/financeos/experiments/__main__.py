"""Experiment CLI (ADR-0045, ADR-0047).

    python -m financeos.experiments run <config> [--workers N] [--force]
python -m financeos.experiments figures <run_dir>
python -m financeos.experiments extrapolate <run_dir>
python -m financeos.experiments timing <config> [--cells K] [--workers N]
python -m financeos.experiments size-check [--workers N] [--replications R]   (g99_size_v2, ADR-0049)
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import shlex
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from financeos.config import ExperimentConfig, deep_merge, load_config
from financeos.config.experiment import expand_cells, expand_grid
from financeos.config.schema import ModelConfig, build
from financeos.experiments import pdpilot as PD
from financeos.experiments import pilot as P
from financeos.experiments import report as R
from financeos.experiments import runner as X
from financeos.experiments import runtime as T
from financeos.experiments import size as S
from financeos.experiments import stress as STRESS
from financeos.experiments.registry import check_bootstrap_seed, check_seeds, load_registry
from financeos.provenance import REPO_ROOT, git_hash, require_checkout

CONFIG_DIR = REPO_ROOT / "experiments" / "configs"
RQ2 = CONFIG_DIR / "rq2_confirmatory.yaml"
CSV = {"index": False, "float_format": "%.10g"}


def _now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S")


def _rel(p: Path) -> str:
    return str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p)


def default_workers() -> int:
    from financeos.experiments.runner import usable_cpus

    return usable_cpus()


def rq2_targets() -> list[T.Target]:
    """Confirmatory targets of the extrapolation (ADR-0050 pt 10): the rq2 grid as configured (theta {0, 0.2},
    200 seeds) and every `variants:` entry (primary cells and sensitivities, 1,000 seeds)."""
    cfg = load_config(RQ2)
    grid = "x".join(str(len(v)) for v in cfg.grid.values())
    note = f"{' x '.join(cfg.grid)} = {grid}; {cfg.model.seeds} seeds"
    out = [T.Target("rq2 grid as configured", cfg, 1, note)]
    for v in cfg.variants:
        out.append(T.Target(f"variant {v.name}", cfg, 1, f"{v.config.seeds} seeds; sweep "
                            + " x ".join(f"{k} {len(x)}" for k, x in v.sweep.items()), variant=v.name))
    return out


def write_tables(out_dir: Path, out: X.RunOutput, cfg: ExperimentConfig) -> dict[str, Path]:
    st = X.settings_of(cfg)
    files: dict[str, Path] = {}
    for name, df in (
        ("cells.csv", X.cells_table(out, st)),
        ("summary.csv", X.summary_table(out, st)),
        ("per_network.csv", X.per_network_table(out, st)),
        ("contrasts.csv", X.contrasts_table(out, st)),
    ):
        df.to_csv(out_dir / name, **CSV)
        files[name] = out_dir / name
    return files


def cmd_run(args: argparse.Namespace) -> int:
    started = _now()
    git_hash()  # cached now: the manifest names the commit the run started from, not the one at its end
    path = Path(args.config).resolve()
    cfg = load_config(path)
    st = X.settings_of(cfg)
    seeds = st.seeds(cfg.model.seeds)
    check_seeds(st.role, seeds, load_registry())
    out_dir = Path(args.out or X.RESULTS_DIR) / st.run_id
    if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
        print(f"{out_dir} exists; use --force to overwrite", file=sys.stderr)
        return 2
    cells = expand_cells(cfg)
    if cfg.stress_rows:
        STRESS.check_alpha_zero(cfg, cells)  # before anything runs (ADR-0050 pt 4)
    out_dir.mkdir(parents=True, exist_ok=True)
    state, hashes = X.load_state(cfg.model)
    print(f"{st.run_id}: {len(cells)} cells x {len(seeds)} seeds, {args.workers} workers", flush=True)
    out = X.execute(cfg, state, data_hashes=hashes, workers=args.workers, cells=cells)
    files = write_tables(out_dir, out, cfg)
    if cfg.stress_rows:
        return _finish_stress(args, cfg, out, out_dir, files, hashes, path, started)
    groups = pd.DataFrame()
    if "alpha" in cfg.grid:
        rows, groups = P.p2_pilot(out, seed=st.bootstrap.seed)
        rows.to_csv(out_dir / "p2_pilot.csv", **CSV)
        groups.to_csv(out_dir / "p2_pilot_groups.csv", **CSV)
        files |= {
            "p2_pilot.csv": out_dir / "p2_pilot.csv",
            "p2_pilot_groups.csv": out_dir / "p2_pilot_groups.csv",
        }
    X.write_runs_npz(out, out_dir / "runs.npz")
    command = "python -m financeos.experiments run " + shlex.quote(_rel(path)) + f" --workers {args.workers}"
    man = X.manifest(
        cfg,
        out,
        state_digest=out.cells[0].runs.state_digest or "",
        data_hashes=hashes,
        files=files,
        command=command,
        started=started,
    )
    X.write_json(out_dir / "manifest.json", man)  # first version: extrapolation reads the runtime from it
    figs = _figures(out_dir)
    runtime = None
    if st.role == "pilot" and RQ2.exists():
        runtime = T.extrapolate(out_dir, rq2_targets())
        runtime.to_csv(out_dir / "runtime.csv", **CSV)
        files["runtime.csv"] = out_dir / "runtime.csv"
    extra: list[str] = []
    main_dir = out_dir.parent / "pilot_v1"
    if st.role == "exploratory" and (main_dir / "runs.npz").exists():
        main_cells = pd.read_csv(main_dir / "cells.csv")
        keys = [k for k in cfg.grid if k in main_cells.columns]
        with np.load(main_dir / "runs.npz") as npz:
            extra = P.ai_comparison(out, npz, main_cells, keys)
    per_shock, _ = T.measured(out_dir)
    text = R.render(
        man=man,
        cells=pd.read_csv(out_dir / "cells.csv"),
        contrasts=pd.read_csv(out_dir / "contrasts.csv"),
        groups=groups,
        cands=P.candidates(groups) if st.role == "pilot" else {},
        warnings=P.advance_warnings(out, cfg.model.shock.housing_drop),
        runtime=runtime,
        per_shock=per_shock,
        figures=[_rel(f) for f in figs if f.suffix == ".png"],
        extra=extra,
        failures=P.failure_diagnostic(out),
    )
    (out_dir / "report.md").write_text(text + "\n", encoding="utf-8")
    files["report.md"] = out_dir / "report.md"
    files |= {f"figures/{f.name}": f for f in figs}
    man = X.manifest(
        cfg,
        out,
        state_digest=out.cells[0].runs.state_digest or "",
        data_hashes=hashes,
        files=files,
        command=command,
        started=started,
    )
    X.write_json(out_dir / "manifest.json", man)
    size = (out_dir / "runs.npz").stat().st_size
    print(f"wrote {out_dir} (runs.npz {size / 1e6:.1f} MB, not in git) in {out.wall_seconds:.0f} s")
    return 0


def _finish_stress(args: argparse.Namespace, cfg: ExperimentConfig, out: X.RunOutput, out_dir: Path,
                   files: dict[str, Path], hashes: dict[str, str], path: Path, started: str) -> int:
    """Stress pilot outputs (ADR-0050 pt 7): shares, map, selection, figure, report, manifest. alpha = 0 only;
    no P2 table, no gap, no extrapolation (the run has no liquidity cells)."""
    from financeos.experiments.figures import stress_map_figure

    sh = STRESS.shares(out, cfg)
    fmap = STRESS.failure_map(sh, cfg)
    sel = STRESS.select(fmap, cfg)
    resp = STRESS.responsiveness(sh, fmap)
    for name, df in (("stress_shares.csv", sh), ("stress_map.csv", fmap), ("stress_selection.csv", sel),
                     ("stress_responsiveness.csv", resp)):
        df.to_csv(out_dir / name, **CSV)
        files[name] = out_dir / name
    X.write_runs_npz(out, out_dir / "runs.npz")
    figs = stress_map_figure(out_dir, [d.name for d in cfg.stress_rows])
    command = "python -m financeos.experiments run " + shlex.quote(_rel(path)) + f" --workers {args.workers}"
    man = X.manifest(cfg, out, state_digest=out.cells[0].runs.state_digest or "", data_hashes=hashes,
                     files=files, command=command, started=started)
    X.write_json(out_dir / "manifest.json", man)  # first version: `measured` reads the runtime from it
    per_shock, _ = T.measured(out_dir)
    text = R.render_stress(man=man, cfg=cfg, fmap=fmap, sel=sel, resp=resp,
                           failures=P.failure_diagnostic(out),
                           per_shock=per_shock, figures=[_rel(f) for f in figs if f.suffix == ".png"])
    (out_dir / "report.md").write_text(text + "\n", encoding="utf-8")
    files["report.md"] = out_dir / "report.md"
    files |= {f"figures/{f.name}": f for f in figs}
    man = X.manifest(cfg, out, state_digest=out.cells[0].runs.state_digest or "", data_hashes=hashes,
                     files=files, command=command, started=started)
    man["stress_rule"] = {"adr": "ADR-0048 pt 3, ADR-0050", "band": list(STRESS.BAND),
                          "measure": "median over draw_* of the share of seeds with F_solvency >= 1",
                          "alpha": 0.0, "gaps_computed": False}
    X.write_json(out_dir / "manifest.json", man)
    size = (out_dir / "runs.npz").stat().st_size
    print(f"wrote {out_dir} (runs.npz {size / 1e6:.1f} MB, not in git) in {out.wall_seconds:.0f} s")
    return 0


def _figures(run_dir: Path) -> list[Path]:
    from financeos.experiments.figures import pilot_figures

    return pilot_figures(run_dir)


def cmd_figures(args: argparse.Namespace) -> int:
    """Redraw the figures from the run's tables; the manifest's file hashes are updated and the redraw is
    recorded (git hash, time), so the manifest always describes the files next to it."""
    import json

    run_dir = Path(args.run_dir)
    figs = _figures(run_dir)
    for f in figs:
        print(f)
    mpath = run_dir / "manifest.json"
    if mpath.exists():
        man = json.loads(mpath.read_text())
        for f in figs:
            man["files"][f"figures/{f.name}"] = {"sha256": X.sha256_file(f), "bytes": f.stat().st_size}
        man.setdefault("figures_redrawn", []).append({"git": git_hash(), "utc": _now()})
        X.write_json(mpath, man)
    return 0


def cmd_extrapolate(args: argparse.Namespace) -> int:
    """Print the rq2 extrapolation from a measured run; with --out also write runtime.csv, report.md and a
    manifest there (ADR-0050 pt 10); --compare <stress run> adds the measured cost ratio of its selected
    cells."""
    started = _now()
    run_dir = Path(args.run_dir)
    df = T.extrapolate(run_dir, rq2_targets())
    tot = df.select_dtypes("number").sum()
    total = pd.DataFrame([{"target": "total", "note": "sum of the rows above", **tot.to_dict()}])
    table = pd.concat([df, total], ignore_index=True)
    lines = R.md_table(table, fmt="{:.4g}")
    notes: list[str] = []
    if args.compare:
        per, _ = T.measured(run_dir)
        cmp_dir = Path(args.compare)
        sel = pd.read_csv(cmp_dir / "stress_selection.csv")
        fmap = pd.read_csv(cmp_dir / "stress_map.csv")
        cells = pd.read_csv(cmp_dir / "cells.csv")
        for _, r in sel[sel["selected"]].iterrows():
            ci = fmap[(fmap["shock.type"] == r["shock.type"]) & (fmap["row_index"] == r["row_index"])]
            c = cells[cells["cell_index"] == int(ci["cell_index"].iloc[0])].iloc[0]
            ratio = c["seconds_per_run"] / per.loc[r["shock.type"], "seconds_per_run"]
            notes.append(f"- {r['shock.type']}: selected stress cell ({r['row_index']}) measured "
                         f"{c['seconds_per_run'] * 1e3:.3f} ms per run in `{cmp_dir.name}` (alpha 0) vs "
                         f"{per.loc[r['shock.type'], 'seconds_per_run'] * 1e3:.3f} ms in `{run_dir.name}`: "
                         "ratio "
                         f"{ratio:.3f}; the stress-tier rows above use the `{run_dir.name}` rate.")
    print("\n".join(lines + [""] + notes))
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        table.to_csv(out / "runtime.csv", **CSV)
        _, man_src = T.measured(run_dir)
        text = [f"# rq2 runtime extrapolation `{out.name}` - generated, do not edit", "",
                f"Git `{git_hash()}`, {started} UTC. Measured per-shock seconds per run from "
                f"`{_rel(run_dir)}` "
                f"(git {man_src['git']}, {man_src['machine']['cpu_model']}, {man_src['machine']['workers']} "
                "workers); config `experiments/configs/rq2_confirmatory.yaml` (draft, not frozen). Local "
                "columns ASSUME the same per-core speed; measure with `make timing`. The bootstrap summaries "
                "are scaled "
                "linearly (ASSUMPTION, `experiments.runtime`).", ""] + lines + [""] + notes
        (out / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")
        files = {k: out / k for k in ("runtime.csv", "report.md")}
        X.write_json(out / "manifest.json", {
            "run_id": out.name, "git": git_hash(), "started_utc": started,
            "command": f"python -m financeos.experiments extrapolate {_rel(run_dir)} --out {_rel(out)}"
            + (f" --compare {_rel(Path(args.compare))}" if args.compare else ""),
            "measured_from": {"dir": _rel(run_dir),
                              "manifest_sha256": X.sha256_file(run_dir / "manifest.json")},
            "config_files": X.config_files(load_config(RQ2)),
            "files": {k: {"sha256": X.sha256_file(p), "bytes": p.stat().st_size} for k, p in files.items()},
        })
    return 0


def cmd_timing(args: argparse.Namespace) -> int:
    """Measure seconds per run on this machine on an evenly spaced sample of cells (nothing is written)."""
    cfg = load_config(Path(args.config).resolve())
    cells = expand_grid(cfg)
    step = max(1, len(cells) // args.cells)
    sample = cells[::step][: args.cells]
    state, hashes = X.load_state(cfg.model)
    out = X.execute(cfg, state, data_hashes=hashes, workers=args.workers, cells=sample)
    runs = sum(c.runs.n_seeds * len(c.runs.networks) for c in out.cells)
    cpu = sum(c.run_seconds + c.summary_seconds for c in out.cells)
    print(
        f"{len(sample)} cells, {runs} runs, wall {out.wall_seconds:.1f} s, {args.workers} workers, "
        f"{cpu / runs * 1e3:.3f} ms per run incl. summaries (cpu), efficiency "
        f"{cpu / (out.wall_seconds * args.workers):.3f}"
    )
    wall_per_run = out.wall_seconds / runs
    for t in rq2_targets():
        n = sum(T.target_runs(t).values())
        print(f"  {t.name}: {n} runs -> {n * wall_per_run / 3600:.2f} h wall here ({args.workers} workers)")
    return 0


# --- G99 size check (ADR-0047 design; re-check of the single split, ADR-0049) ------------------------------

SIZE_RUN_ID = "g99_size_v2"
SIZE_BLOCK = "g99_size_v1"  # the same registered pool as g99_size_v1 (ADR-0049 pt 3)
SIZE_SHOCKS = ("rate", "combined")
SIZE_RESAMPLES = 9999
SIZE_SEED = 2_000_000
POWER_NETWORKS = ("maxent", "greedy", "draw_000")
POWER_MULTIPLES = (0.5, 1.0, 2.0, 4.0)
POWER_N_REF = 200  # planted gap = k x sd(L_sys) / sqrt(200) for every seed count (comparable CHF mn)
PRIMARY_SEEDS = 1000  # ADR-0048 pt 1: primary cells run 1,000 confirmatory seeds
G114_LABEL = "funding_drop unsourced (G114)"  # ADR-0048 pt 5: every liquidity / combined result


def size_model(shock: str) -> ModelConfig:
    """Main pilot model (ADR-0045 pt 1) at the ADR-0007 neutral technology, theta 0.2, beta_spread 0.1."""
    cfg = load_config(CONFIG_DIR / "pilot_grid.yaml")
    raw = deep_merge(
        cfg.model_raw,
        {
            "credit": {"accuracy_gain": 0.0, "rho_A": 0.0, "theta": 0.2, "beta_spread": 0.1},
            "adoption": {"alpha": 1.0},
            "shock": {"type": shock},
        },
    )
    return build(ModelConfig, raw)


def size_settings(
    rq2_alphas: tuple[float, ...], pilot_alphas: tuple[float, ...], reps: int
) -> list[S.Setting]:
    """g99_size_v1 shapes (confirmatory 200 seeds x 11 alphas, pilot 20 x 3) and, added by ADR-0049 pt 3, the
    primary-cell seed count 1,000 with 3 alphas (11 x 1,000 seeds exceed the 4,000-seed pool)."""
    return [
        S.Setting("confirmatory shape: 200 seeds, 11 alphas", 200, rq2_alphas, reps),
        S.Setting("pilot shape: 20 seeds, 3 alphas", 20, pilot_alphas, reps),
        S.Setting("primary seed count: 1000 seeds, 3 alphas (pool limit)", PRIMARY_SEEDS, pilot_alphas, reps),
    ]


def cmd_size(args: argparse.Namespace) -> int:
    started = _now()
    git_hash()  # cached at the start (see cmd_run)
    block = next(b for b in load_registry() if b.name == SIZE_BLOCK)
    check_seeds("size_check", list(block.seeds), load_registry())
    out_dir = X.RESULTS_DIR / SIZE_RUN_ID
    if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
        print(f"{out_dir} exists; use --force to overwrite", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    pilot = load_config(CONFIG_DIR / "pilot_grid.yaml")
    pst = X.settings_of(pilot)
    state, hashes = X.load_state(pilot.model)
    from financeos.engine.run import band_for_config

    networks = band_for_config(pilot.model, state, pst.network_seed)
    names = tuple(networks)
    seeds = list(block.seeds)
    pools: dict[str, np.ndarray] = {}
    timing: dict[str, float] = {}
    for shock in SIZE_SHOCKS:
        m = size_model(shock)
        S.check_neutral(m, state, networks["maxent"], seeds[:3], (0.0, 0.3, 0.5, 1.0))
        pools[shock], timing[f"pool_{shock}"] = S.timed(
            S.build_pool, m, state, networks, seeds, workers=args.workers
        )
        print(f"pool {shock}: {timing[f'pool_{shock}']:.0f} s", flush=True)
    np.savez_compressed(out_dir / "pools.npz", seeds=np.asarray(seeds), networks=np.asarray(names), **pools)  # type: ignore[arg-type]
    rq2_alphas = tuple(float(a) for a in load_config(RQ2).grid["alpha"])
    pilot_alphas = tuple(float(a) for a in pilot.grid["alpha"])
    settings = size_settings(rq2_alphas, pilot_alphas, args.replications)
    frames = []
    for i, s in enumerate(settings):
        p, timing[s.name] = S.timed(S.run_setting, s, pools, names, seed=SIZE_SEED + i,
                                    resamples=SIZE_RESAMPLES, workers=args.workers)
        frames.append(p)
        print(f"{s.name}: {timing[s.name]:.0f} s", flush=True)
    size_p = pd.concat(frames, ignore_index=True)
    size_rates = S.rates(size_p)
    size_rates["labels"] = [G114_LABEL if "combined" in str(c) else "" for c in size_rates["cell"]]
    verdict = S.size_verdict(size_rates)
    ok = bool(verdict["within_bound"].all())
    # power: planted gap W(1) - W(0.5) = k sd(L_sys) / sqrt(200), on three networks (ADR-0047 pt 4c), at the
    # confirmatory shape (200 seeds, 11 alphas) and at the primary seed count (1,000 seeds, 3 alphas)
    power_rows = []
    shapes = ((200, rq2_alphas), (PRIMARY_SEEDS, pilot_alphas))
    for n, alphas in shapes:
        for shock in SIZE_SHOCKS:
            for j, k in enumerate(POWER_MULTIPLES):
                col = [names.index(x) for x in POWER_NETWORKS]
                sd = float(np.std(pools[shock][:, col], ddof=1))
                delta = k * sd / np.sqrt(POWER_N_REF)
                s = S.Setting(f"power n={n} {shock} k={k}", n, alphas, max(1, args.replications // 2),
                              planted=delta, networks=POWER_NETWORKS)
                p, _ = S.timed(S.run_setting, s, {shock: pools[shock]}, names,
                               seed=SIZE_SEED + 100 + 10 * j + n, resamples=SIZE_RESAMPLES,
                               workers=args.workers)
                r = S.rates(p).iloc[0].to_dict()
                power_rows.append({"seeds": n, "alphas": len(alphas), "shock": shock, "k": k,
                                   "planted_gap_chf_mn": delta, "sd_l_sys_pool": sd,
                                   "resamples": SIZE_RESAMPLES,
                                   "labels": G114_LABEL if shock == "combined" else "", **r})
    power = pd.DataFrame(power_rows)
    size_p.to_csv(out_dir / "pvalues.csv", **CSV)
    size_rates.to_csv(out_dir / "size.csv", **CSV)
    verdict.to_csv(out_dir / "size_verdict.csv", **CSV)
    power.to_csv(out_dir / "power.csv", **CSV)
    reps = args.replications
    lines = [
        f"# G99 size re-check `{SIZE_RUN_ID}` - generated, do not edit",
        "",
        f"Git `{git_hash()}`, started {started} UTC. Design: ADR-0047, re-check ADR-0049 of the "
        "pre-registered test as amended by ADR-0048 pt 1 (single split: alpha* on half A, T = W(1) - "
        "W(alpha*) on half B, "
        f"paired bootstrap over half B, `metrics.inference.p2_test`). Null: ADR-0007 neutral technology "
        f"(gain 0, rho_A 0), theta 0.2, beta_spread 0.1, main pilot model; pool = seeds "
        f"{seeds[0]}..{seeds[-1]} ({len(seeds)}, the `g99_size_v1` pool) x {len(names)} networks "
        "(pilot band, "
        f"network seed {pst.network_seed}); alpha neutrality checked bit for bit on 3 seeds before use. Each "
        "replication draws disjoint seeds per alpha without replacement; "
        f"B = {SIZE_RESAMPLES}; {reps} replications per size setting. Rejection = p <= 0.05 (one-cell Holm "
        "threshold). The per-network SE treats networks as independent (they share seeds, so it is a lower "
        "bound); at 1,000 seeds x 3 alphas a replication uses 3,000 of the 4,000 pool seeds, so replications "
        "overlap strongly and that SE is a lower bound too.",
        f"Labels: every `combined` row: {G114_LABEL}.",
        "",
        "## Acceptance (ADR-0048 pt 1: per-network rate <= 0.05 + 2 SE in every setting)",
        "",
        f"Result: {'every setting within the bound' if ok else 'BOUND EXCEEDED in at least one setting'}.",
        "",
    ]
    lines += R.md_table(verdict[["setting", "cell", "rejection_rate_per_network", "mc_se_if_independent",
                                 "bound_level_plus_2se", "within_bound", "labels"]], fmt="{:.4g}")
    lines += ["", "## Size", ""] + R.md_table(size_rates, fmt="{:.4g}")
    lines += ["", "## Power (planted gap at alpha 0.5; k x sd(L_sys) / sqrt(200) for both seed counts)", ""]
    lines += R.md_table(
        power[["seeds", "alphas", "shock", "k", "planted_gap_chf_mn", "replications",
               "rejection_rate_per_network", "min_network_rate", "max_network_rate", "labels"]],
        fmt="{:.4g}",
    )
    lines += ["", "## Timing (s)", ""] + [f"- {k}: {v:.0f}" for k, v in timing.items()] + [""]
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    files = {k: out_dir / k for k in ("size.csv", "size_verdict.csv", "power.csv", "report.md")}
    man = {
        "run_id": SIZE_RUN_ID,
        "design": "ADR-0047, ADR-0049",
        "git": git_hash(),
        "started_utc": started,
        "command": f"python -m financeos.experiments size-check --workers {args.workers} "
        f"--replications {reps}",
        "seeds": {"start": seeds[0], "count": len(seeds), "registry_block": SIZE_BLOCK},
        "network_seed": pst.network_seed,
        "networks": list(names),
        "shocks": list(SIZE_SHOCKS),
        "labels": {"combined": G114_LABEL},
        "resamples": SIZE_RESAMPLES,
        "replication_seed": SIZE_SEED,
        "replications": reps,
        "settings": [dataclasses.asdict(x) for x in settings],
        "within_bound_all_settings": ok,
        "models": {s: dataclasses.asdict(size_model(s)) for s in SIZE_SHOCKS},
        "data": hashes,
        "timing_seconds": timing,
        "machine": X.machine_info(args.workers),
        "files": {k: {"sha256": X.sha256_file(p), "bytes": p.stat().st_size} for k, p in files.items()},
        "not_in_git": ["pools.npz", "pvalues.csv"],
    }
    X.write_json(out_dir / "manifest.json", man)
    print("\n".join(lines))
    return 0


ARCHIVE_DIR = REPO_ROOT / "docs" / "results"
ARCHIVE_MAX_BYTES = 10_000_000  # raw arrays and anything above ~10 MB stay out of git (ADR-0045 pt 6)
NOT_ARCHIVED = ("runs.npz", "pools.npz", "pvalues.csv")


def cmd_archive(args: argparse.Namespace) -> int:
    """Copy a run's manifest, tables, report and figures to docs/results/<run_id>/ (committed; results/ stays
    git-ignored). Byte copies: the sha256 values in manifest.json still apply."""
    import shutil

    run_dir = Path(args.run_dir).resolve()
    dest = ARCHIVE_DIR / run_dir.name
    files = [p for p in sorted(run_dir.rglob("*")) if p.is_file() and p.name not in NOT_ARCHIVED]
    big = [p for p in files if p.stat().st_size > ARCHIVE_MAX_BYTES]
    if big:
        print(f"refused: files above {ARCHIVE_MAX_BYTES} bytes: {[str(p) for p in big]}", file=sys.stderr)
        return 2
    if dest.exists():
        shutil.rmtree(dest)
    for p in files:
        target = dest / p.relative_to(run_dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
    print(f"archived {len(files)} files to {_rel(dest)}")
    return 0


def cmd_pd_pilot(args: argparse.Namespace) -> int:
    """PD-bias exploratory pilot (ADR-0056): `run` -> results/<run_id>/ (raw, git-ignored); `report` ->
    docs/results/<run_id>/ (tables, figures, report.md, manifest.json; committed)."""
    if args.action == "run":
        started = _now()
        git = git_hash()  # read at the start: the manifest names the commit the run started from
        path = Path(args.config).resolve()
        cfg = load_config(path)
        st = X.settings_of(cfg)
        todo = PD.cells_of(cfg)
        seeds = st.seeds(todo[0][1].config.seeds)
        blocks = load_registry()
        check_seeds(st.role, seeds, blocks)
        check_bootstrap_seed(st.bootstrap.seed, blocks)  # G129, ADR-0061 pt 5
        PD.diagnostics_of(cfg)  # refuse a diagnostic row that is not a pure diagnostic before any run
        out_dir = Path(args.out or X.RESULTS_DIR) / st.run_id
        if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
            print(f"{out_dir} exists; use --force to overwrite", file=sys.stderr)
            return 2
        print(f"{st.run_id}: {len(todo)} cells x {len(seeds)} seeds, {args.workers} workers", flush=True)
        cells, networks, seeds_, wall, hashes = PD.execute(cfg, workers=args.workers)
        PD.write_raw(out_dir, cfg, path, cells, networks, seeds_, wall, args.workers, hashes, git, started)
        print(f"wrote {_rel(out_dir)} ({wall:.0f} s)")
        return 0
    run_dir = Path(args.config).resolve()
    manifest = __import__("json").loads((run_dir / "manifest.json").read_text())
    dest = ARCHIVE_DIR / run_dir.name
    meta = __import__("json").loads((run_dir / "cells.json").read_text())
    rep = PD.report
    if any("diagnostic_of" in m for m in meta):  # floors / requirement view / diagnostic rows (ADR-0061)
        from financeos.experiments.pdreport import report as rep
    rep(run_dir, dest, resamples=manifest["bootstrap"]["resamples"], seed=manifest["bootstrap"]["seed"])
    print(f"wrote {_rel(dest)}")
    return 0


def cmd_equilibrium(args: argparse.Namespace) -> int:
    """Engine best responses, planner and EXT (ADR-0095) -> results/<run_id>/; `archive` commits it."""
    from financeos.experiments import equilibrium as EQ

    started, git = _now(), git_hash()
    path = Path(args.config).resolve()
    run = EQ.load(path)
    blocks = load_registry()
    check_seeds(run.role, list(run.seed_range), blocks)
    check_bootstrap_seed(EQ.A.BOOTSTRAP_SEED, blocks)
    out_dir = Path(args.out or X.RESULTS_DIR) / run.run_id
    if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
        print(f"{out_dir} exists; use --force to overwrite", file=sys.stderr)
        return 2
    print(f"{run.run_id}: {len(run.rows)} rows x {run.seeds} seeds, {args.workers} workers", flush=True)
    t0 = __import__("time").perf_counter()
    results, hashes, nets = EQ.execute(path, args.workers)
    wall = __import__("time").perf_counter() - t0
    EQ.write(out_dir, path, results, hashes, nets, git, started, wall, args.workers)
    print(f"wrote {_rel(out_dir)} ({wall:.0f} s)")
    return 0


def cmd_shapley(args: argparse.Namespace) -> int:
    """Exact Shapley attribution over five channels (ADR-0096) -> results/<run_id>/; `archive` commits it."""
    from financeos.experiments import shapley as SHX

    started, git = _now(), git_hash()
    path = Path(args.config).resolve()
    run = SHX.load(path)
    blocks = load_registry()
    check_seeds(run.role, list(run.seed_range), blocks)
    for k in range(len(SHX.SH.PLAYERS) + 1):  # the totals' stream and one stream per player
        check_bootstrap_seed(SHX.SH.BOOTSTRAP_SEED + k, blocks)
    out_dir = Path(args.out or X.RESULTS_DIR) / run.run_id
    if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
        print(f"{out_dir} exists; use --force to overwrite", file=sys.stderr)
        return 2
    print(f"{run.run_id}: {len(run.rows)} rows x {run.seeds} seeds x 32 coalitions", flush=True)
    t0 = __import__("time").perf_counter()
    results, hashes, nets = SHX.execute(path, args.workers)
    wall = __import__("time").perf_counter() - t0
    SHX.write(out_dir, path, results, hashes, nets, git, started, wall, args.workers)
    print(f"wrote {_rel(out_dir)} ({wall:.0f} s)")
    return 0


def cmd_ablation(args: argparse.Namespace) -> int:
    """Leave-one-out and add-one channel ablations (ADR-0099) -> results/<run_id>/; `archive` commits it."""
    from financeos.experiments import ablation as AB

    started, git = _now(), git_hash()
    path = Path(args.config).resolve()
    arun = AB.load(path)
    run = arun.run
    blocks = load_registry()
    check_seeds(run.role, list(run.seed_range), blocks)
    for k in range(len(AB.SH.PLAYERS)):
        for j in range(len(AB.SH.ABLATIONS)):
            check_bootstrap_seed(AB.SH.BOOTSTRAP_SEED + AB.SH.ABLATION_SEED_OFFSET + 10 * k + j, blocks)
    if not (arun.reference / "coalitions.csv").is_file():
        print(f"reference run {arun.reference} has no coalitions.csv", file=sys.stderr)
        return 2
    out_dir = Path(args.out or X.RESULTS_DIR) / run.run_id
    if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
        print(f"{out_dir} exists; use --force to overwrite", file=sys.stderr)
        return 2
    n_coal = len(AB.SH.ablation_coalitions(AB.SH.PLAYERS))
    print(f"{run.run_id}: {len(run.rows)} rows x {run.seeds} seeds x {n_coal} coalitions", flush=True)
    t0 = __import__("time").perf_counter()
    results, hashes, nets = AB.execute(path, args.workers)
    wall = __import__("time").perf_counter() - t0
    AB.write(out_dir, path, results, hashes, nets, git, started, wall, args.workers)
    print(f"wrote {_rel(out_dir)} ({wall:.0f} s)")
    return 0


def cmd_policies(args: argparse.Namespace) -> int:
    """Policy contrasts against no policy (ADR-0097) -> results/<run_id>/; `archive` commits it."""
    from financeos.experiments import policies as POX

    started, git = _now(), git_hash()
    path = Path(args.config).resolve()
    run = POX.load(path)
    blocks = load_registry()
    check_seeds(run.role, list(run.seed_range), blocks)
    check_bootstrap_seed(POX.PO.BOOTSTRAP_SEED, blocks)
    out_dir = Path(args.out or X.RESULTS_DIR) / run.run_id
    if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
        print(f"{out_dir} exists; use --force to overwrite", file=sys.stderr)
        return 2
    n_cfg = len(run.levels) + 1
    print(f"{run.run_id}: {len(run.rows)} rows x {run.seeds} seeds x {n_cfg} configs", flush=True)
    t0 = __import__("time").perf_counter()
    results, hashes, nets = POX.execute(path, args.workers)
    wall = __import__("time").perf_counter() - t0
    POX.write(out_dir, path, results, hashes, nets, git, started, wall, args.workers)
    print(f"wrote {_rel(out_dir)} ({wall:.0f} s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    require_checkout("python -m financeos.experiments")
    ap = argparse.ArgumentParser(prog="python -m financeos.experiments")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("config")
    r.add_argument("--workers", type=int, default=default_workers())
    r.add_argument("--force", action="store_true")
    r.add_argument("--out", default=None, help="results root (default results/)")
    f = sub.add_parser("figures")
    f.add_argument("run_dir")
    e = sub.add_parser("extrapolate")
    e.add_argument("run_dir")
    e.add_argument("--out", default=None, help="write runtime.csv, report.md, manifest.json here")
    e.add_argument("--compare", default=None, help="a stress pilot run dir (selected cells' cost ratio)")
    t = sub.add_parser("timing")
    t.add_argument("config")
    t.add_argument("--cells", type=int, default=24)
    t.add_argument("--workers", type=int, default=default_workers())
    s = sub.add_parser("size-check")
    s.add_argument("--workers", type=int, default=default_workers())
    s.add_argument("--replications", type=int, default=1000)
    s.add_argument("--force", action="store_true")
    ar = sub.add_parser("archive")
    ar.add_argument("run_dir")
    pdp = sub.add_parser("pd-pilot")
    pdp.add_argument("action", choices=["run", "report"])
    pdp.add_argument("config", help="run: experiment config; report: results/<run_id> directory")
    pdp.add_argument("--workers", type=int, default=default_workers())
    pdp.add_argument("--force", action="store_true")
    pdp.add_argument("--out", default=None, help="results root (default results/)")
    eqp = sub.add_parser("equilibrium")
    eqp.add_argument("config")
    eqp.add_argument("--workers", type=int, default=default_workers())
    eqp.add_argument("--force", action="store_true")
    eqp.add_argument("--out", default=None, help="results root (default results/)")
    pol = sub.add_parser("policies")
    pol.add_argument("config")
    pol.add_argument("--workers", type=int, default=default_workers())
    pol.add_argument("--force", action="store_true")
    pol.add_argument("--out", default=None, help="results root (default results/)")
    abl = sub.add_parser("ablation")
    abl.add_argument("config")
    abl.add_argument("--workers", type=int, default=default_workers())
    abl.add_argument("--force", action="store_true")
    abl.add_argument("--out", default=None, help="results root (default results/)")
    shp = sub.add_parser("shapley")
    shp.add_argument("config")
    shp.add_argument("--workers", type=int, default=default_workers())
    shp.add_argument("--force", action="store_true")
    shp.add_argument("--out", default=None, help="results root (default results/)")
    a = ap.parse_args(argv)
    fn: dict[str, Any] = {
        "run": cmd_run,
        "figures": cmd_figures,
        "extrapolate": cmd_extrapolate,
        "timing": cmd_timing,
        "size-check": cmd_size,
        "archive": cmd_archive,
        "pd-pilot": cmd_pd_pilot,
        "equilibrium": cmd_equilibrium,
        "shapley": cmd_shapley,
        "ablation": cmd_ablation,
        "policies": cmd_policies,
    }
    return int(fn[a.cmd](a))


if __name__ == "__main__":
    sys.exit(main())
