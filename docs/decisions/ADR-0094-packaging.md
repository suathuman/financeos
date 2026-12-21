# ADR-0094: Installable package with bundled inputs

- Status: accepted (Claude, 2026-12-21; reversible by Suat)
- Context: docs/04 M6 asks for `pip install financeos`. The API (ADR-0092) reads its configurations, the seed
  registry and the bank and SNB inputs from repository paths. An installed wheel had none of them.

## Decision

1. **The inputs ship in the wheel at their repository-relative paths**, under `financeos/_bundle/`:
   - `experiments/configs`, `experiments/seed_registry.yaml`;
   - `data/external/banks`, `data/external/snb/2026-10-03`;
   - `DATA_NOTICE.md`, `LICENSE`.

   Hatch `force-include` names directories, not file lists, so a new bank file cannot drop out. A test checks that
   every bundled file is byte-identical to the repository. No file moves, so manifests, input hashes and provenance
   strings stay the same.
2. **One resolver.** `financeos.provenance.REPO_ROOT` is the checkout when `pyproject.toml`,
   `src/financeos/provenance.py` and `experiments/seed_registry.yaml` all exist there; otherwise it is the bundle.
   Every module that read `parents[3]` now uses it.
3. **No git outside a checkout.**
   - An installed package may sit inside an unrelated repository, so `git_hash` reports `installed-<version>` and
     `code_tree` is `None`.
   - API provenance adds `package_version` and `mode` (`checkout` / `installed`).
4. **Scope of the wheel.**
   - Included: `financeos.api` and the engine.
   - Not included: the demo, the experiment CLI and the reports, which read `results/` and `docs/`. They refuse
     outside a checkout with a clear message (`require_checkout`). Bundling results would ship data that change
     with every run.
5. **Equality, not similarity.** `scripts/wheel_smoke.py --locked` (run in CI) does the following:
   - builds the wheel and installs it in a fresh venv with dependency versions pinned to `uv.lock`;
   - runs a fixed API probe outside the repository with `python -I`;
   - requires its output to be identical to the checkout's, provenance aside;
   - checks that `financeos.api` imports no plotting or app package.

   Without `--locked`, a fresh environment may resolve other numpy/scipy/pandas versions. On 2026-12-21, Python
   3.11 resolved numpy 2.4.6 against 2.5.3 in the lock. The largest relative difference over the probe's outputs
   was 2.1e-12, printed by the script; most fields differed only in the last bit. That mode then checks relative
   1e-10 and reports the version difference and the largest difference. Bit-identical outputs
   (CLAUDE.md section 6) are promised for one environment, not across library versions.
6. **Data terms.** Apache-2.0 covers the code only; `DATA_NOTICE.md` states the data terms.
   - SNB data may be used for non-commercial purposes with the source named
     (https://www.snb.ch/en/srv/disclaimer_copyright, quoted in `provenance.json`).
   - The bank inputs are single figures with document URL, sha256 and page; the reports are not included.
   - The bundle redistributes nothing the public repository does not already carry.
7. **Not on PyPI.** Install with `pip install "git+https://github.com/suathuman/financeos"`. Uploading to PyPI
   is publishing (Hard Rule 7) and is Suat's decision.

## Consequences

- Wheel 1.5 MB, of which the SNB snapshot is the largest part.
- A researcher can run the API without cloning. Numbers match the clone exactly under the locked versions.
- The documented `pip install "git+..."` command was run from a fresh venv outside the repository, and the
  quickstart ran (2026-12-21).
- `authors` is not set in the package metadata until Suat decides how his name appears.
- Version 0.1.0.
