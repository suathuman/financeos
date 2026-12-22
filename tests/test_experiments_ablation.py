"""Ablation runs (ADR-0099): config checks, the reference check against a Shapley run of the same seeds,
aggregate-only outputs."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from financeos.counterfactual import shapley as SH
from financeos.experiments import ablation as AB
from financeos.experiments import shapley as SHX
from financeos.experiments.registry import check_seeds, load_registry

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "experiments" / "configs" / "ablation_v1.yaml"
SH_CONFIG = ROOT / "experiments" / "configs" / "shapley_v1.yaml"


def _small(tmp_path: Path, reference: Path | None = None, **over: object) -> Path:
    d = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    d.update({"seeds": 3, "networks": ["maxent"], "resamples": 99, "rows": [d["rows"][0], d["rows"][4]]})
    d.update(over)
    d["base"] = str(CONFIG.parent / d["base"])
    if reference is not None:
        d["reference"] = str(reference)
    p = tmp_path / "ab.yaml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    return p


def test_committed_config_matches_shapley_v1_and_uses_its_registered_block():
    """ADR-0099 pt 4: same rows, band and seeds as the reference run, in a block of its own."""
    arun = AB.load(CONFIG)
    ref = SHX.load(SH_CONFIG)
    run = arun.run
    assert arun.reference == (ROOT / "docs" / "results" / "shapley_v1").resolve()
    assert (run.rows, run.seed_range, run.network_seed, run.networks, run.base) == (
        ref.rows, ref.seed_range, ref.network_seed, ref.networks, ref.base)
    blocks = load_registry()
    check_seeds(run.role, list(run.seed_range), blocks)
    assert any(b.name == "ablation_v1" and b.start == run.seed_start and b.count == run.seeds for b in blocks)


@pytest.mark.parametrize("bad", [{"role": "confirmatory"}, {"seeds": 1}, {"extra": 1}])
def test_bad_configs_are_refused(tmp_path, bad):
    with pytest.raises(ValueError):
        AB.load(_small(tmp_path, **bad))


def test_reference_key_is_required(tmp_path):
    d = yaml.safe_load(_small(tmp_path).read_text(encoding="utf-8"))
    d.pop("reference")
    p = tmp_path / "noref.yaml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    with pytest.raises(ValueError, match="keys"):
        AB.load(p)


@pytest.mark.slow
def test_small_run_agrees_with_a_shapley_run_of_the_same_seeds_and_is_aggregate_only(tmp_path):
    sh_cfg = yaml.safe_load(_small(tmp_path).read_text(encoding="utf-8"))
    sh_cfg.pop("reference")
    sh_cfg.update({"run_id": "shapley_small", "label": "channel_shapley"})
    sh_path = tmp_path / "sh.yaml"
    sh_path.write_text(yaml.safe_dump(sh_cfg), encoding="utf-8")
    res, hashes, nets = SHX.execute(sh_path, workers=1)
    ref_dir = tmp_path / "ref"
    SHX.write(ref_dir, sh_path, res, hashes, nets, "test", "now", 0.0, 1)

    path = _small(tmp_path, reference=ref_dir)
    one, hashes, nets = AB.execute(path, workers=1)
    two, _, _ = AB.execute(path, workers=2)

    def strip(rs):
        return [{k: v for k, v in r.items() if k != "seconds"} for r in rs]

    assert strip(one) == strip(two)
    out = tmp_path / "out"
    AB.write(out, path, one, hashes, nets, "test", "now", 0.0, 1)
    ref = pd.read_csv(out / "reference.csv")
    assert len(ref) == 2 * 12 * len(SH.COMPONENTS) and ref["agrees"].all()
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "1. Reference check: all" in report
    assert "ai_correlation (loo)" in report and "ai_correlation (add)" in report  # theta 0 row: null
    files = ("summary.csv", "coalitions.csv", "band.csv", "reference.csv", "report.md")
    text = "".join((out / f).read_text(encoding="utf-8") for f in files)
    banks = yaml.safe_load((ROOT / "data/external/banks/samples/2025_v2.yaml").read_text(encoding="utf-8"))
    assert not any(b in text for b in banks["banks"])
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["adr"] == "ADR-0099" and manifest["reference"]["agrees"] is True

    # a reference that disagrees is reported as a finding, not hidden and not an error
    coal = pd.read_csv(ref_dir / "coalitions.csv")
    coal.loc[0, "L_sys"] += 1.0
    coal.to_csv(ref_dir / "coalitions.csv", index=False)
    AB.rerender(out, path)
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "1. Reference check: 1 of" in report and "Finding, not an error" in report
