"""Page check for per-bank extraction files (ADR-0010 point 3). LOCAL ONLY: needs the bank PDFs.

    uv run python scripts/verify_bank_extracts.py [data/external/banks/2025 | <one bank>.yaml]

For every bank YAML: download each cited PDF into data/raw/banks/<year>/<bank_id>/ (git-ignored) if
missing, check its sha256 against the YAML, extract the cited page with `pdftotext -layout`, and check
that label and cell appear on one line. Intragroup structural zeros (value 0 with a reason, ADR-0023) have
no page and are recorded as "structural-zero"; `financeos.data.build` checks them against the SNB list.
Also runs cross-field consistency checks (CET1 capital / RWA vs
the CET1 ratio). Writes verification.json next to the YAML files; exits 1 if any field fails.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from financeos.data.bank_extracts import STRUCTURAL_ZERO, BankExtract, check_page, load_extract

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0 (research data verification; FinanceOS)"}


def pdf_path(ex: BankExtract, doc_id: str) -> Path:
    year = ex.path.parent.name
    return ROOT / "data" / "raw" / "banks" / year / ex.bank_id / f"{doc_id}.pdf"


def ensure_pdf(ex: BankExtract, doc_id: str) -> Path:
    path = pdf_path(ex, doc_id)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(ex.documents[doc_id]["url"], headers=UA)
        with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310 (URL from our own YAML)
            path.write_bytes(resp.read())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != ex.documents[doc_id]["sha256"]:
        raise SystemExit(f"{ex.bank_id}/{doc_id}: sha256 mismatch ({digest}); document changed?")
    return path


def page_text(path: Path, page: int) -> str:
    out = subprocess.run(
        ["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(path), "-"],
        check=True, capture_output=True, text=True,
    )
    return out.stdout


def verify(ex: BankExtract) -> tuple[dict[str, str], list[str]]:
    results: dict[str, str] = {}
    messages: list[str] = []
    for name, fv in ex.fields.items():
        if fv.value is None:
            results[name] = "missing"
            continue
        if not fv.sources:  # structural zero (ADR-0023): no cell to check; data.build checks the SNB list
            results[name] = STRUCTURAL_ZERO
            continue
        statuses = []
        for src in fv.sources:
            st, problems = check_page(page_text(ensure_pdf(ex, src.doc), src.page), src)
            statuses.append(st)
            messages += [f"  {name}: {st}: {p}" for p in problems]
        status = next((s for s in ("fail", "weak") if s in statuses), "pass")
        if status == "weak" and fv.manual_check:
            status = "pass-manual"
        results[name] = status
    v = {n: fv.value for n, fv in ex.fields.items()}
    cap, rwa, ratio = v["cet1_capital"], v["rwa"], v["cet1_ratio"]
    if cap is not None and rwa is not None and ratio is not None and abs(cap / rwa - ratio) > 5e-4:
        messages.append(f"  consistency: cet1_capital/rwa = {cap / rwa:.4f} vs cet1_ratio {ratio:.4f}")
        for n in ("cet1_capital", "rwa", "cet1_ratio"):
            results[n] = "fail"
    return results, messages


def main(argv: list[str]) -> int:
    target = Path(argv[1]) if len(argv) > 1 else ROOT / "data" / "external" / "banks" / "2025"
    single = target.suffix == ".yaml"  # one file: print only, do not write verification.json
    directory = target.parent if single else target
    report: dict[str, object] = {"checked": datetime.now(UTC).isoformat(timespec="seconds"), "banks": {}}
    banks: dict[str, object] = {}
    failed = False
    for path in [target] if single else sorted(directory.glob("*.yaml")):
        ex = load_extract(path)
        results, messages = verify(ex)
        banks[ex.bank_id] = {"yaml_sha256": ex.file_sha256(), "fields": results}
        n_ok = sum(r in ("pass", "pass-manual") for r in results.values())
        print(f"{ex.bank_id}: {n_ok}/{len(results)} verified")
        for m in messages:
            print(m)
        failed |= any(r in ("fail", "weak") for r in results.values())
    report["banks"] = banks
    if single:
        return 1 if failed else 0
    (directory / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
