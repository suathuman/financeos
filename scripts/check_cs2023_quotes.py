"""Check every quote in data/external/history/cs2023/facts.yaml against its cited page (ADR-0101).

Usage: python scripts/check_cs2023_quotes.py <dir with the source PDFs>

The PDFs stay outside git (public repository; only URLs, hashes, pages and short quotes are committed). Each
PDF is found by its sha256 from facts.yaml, so file names do not matter. A quote passes if, after joining
hyphenated line breaks and collapsing whitespace, it occurs on the cited printed page. Printed page = PDF page
index minus the offset below (checked on the cited pages, 2026-12-22). Sources without a PDF in the directory
are reported as not checked. Exit code 1 if any checked quote is missing.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
FACTS = ROOT / "data" / "external" / "history" / "cs2023" / "facts.yaml"
OFFSET = {"FINMA23": 0, "PUK24": 0, "FC24": 1, "SNBFSR23": 2, "CSAR22": 2, "CSER4Q22": 0, "SNBPR0319": 0}


def norm(s: str) -> str:
    s = s.replace("\u00ad", "").replace("\u2019", "'").replace("\ufeff", "").replace("\u2011", "-")
    return re.sub(r"\s+", " ", s).strip()


def variants(text: str) -> list[str]:
    t = re.sub("\u00ad\\s*\n\\s*", "", text)
    return [norm(t), norm(re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)), norm(re.sub(r"-\s*\n\s*", "-", t))]


def cited(node: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if "quote" in node and "source" in node:
            out.append(node)
        for v in node.values():
            out += cited(v)
    elif isinstance(node, list):
        for v in node:
            out += cited(v)
    return out


def main(pdf_dir: Path) -> int:
    import pymupdf

    facts = yaml.safe_load(FACTS.read_text(encoding="utf-8"))
    by_hash = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in pdf_dir.glob("*.pdf")}
    docs = {
        k: pymupdf.open(by_hash[s["sha256"]]) for k, s in facts["sources"].items() if s["sha256"] in by_hash
    }
    items = cited(facts["observables"]) + cited(facts["statements"])
    w = facts["window"]["quote"]
    items.append({"source": w["source"], "page": w["page"], "quote": w["text"]})
    bad = unchecked = 0
    for c in items:
        doc = docs.get(c["source"])
        if doc is None:
            unchecked += 1
            continue
        idx = int(c["page"]) + OFFSET[c["source"]] - 1
        if not any(norm(c["quote"]) in v for v in variants(doc[idx].get_text())):
            bad += 1
            print(f"MISSING {c['source']} p. {c['page']}: {c['quote'][:80]}")
    print(f"{len(items)} quotes, {len(items) - unchecked} checked, {bad} missing, {unchecked} without a PDF")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
