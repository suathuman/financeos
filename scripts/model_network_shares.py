"""Share of the 2025_v2 sample (and of all nodes) held by banks that state a shared rating-model provider (R1,
ADR-0087), from the committed bank table and `model_network_2025.yaml`. Prints shares only; no bank named."""

from __future__ import annotations

from pathlib import Path

import yaml

from financeos.data import build as B

NETWORK = Path(__file__).resolve().parents[1] / "data" / "external" / "banks" / "model_network_2025.yaml"


def main() -> None:
    net = yaml.safe_load(NETWORK.read_text(encoding="utf-8"))["banks"]
    t = B.build(B.DEFAULT_BANKS_DIR, B.DEFAULT_SNB_DIR, B.DEFAULT_SNB_LIST, sample="2025_v2").table
    banks = t[t.node_type == "bank"].set_index("bank_id")
    users = [b for b, v in net.items() if "RSN" in str(v["rating_model"]["provider"])]
    print(f"banks stating the shared provider: {len(users)} of {len(banks)}")
    for f in ("total_assets", "corporate_loans", "mortgages"):
        print(f"{f}: {banks.loc[users, f].sum() / banks[f].sum():.3f} of the sample, "
              f"{banks.loc[users, f].sum() / t[f].sum():.3f} of all nodes")
    cr = banks[banks.group.isin(["cantonal", "regional"])]
    print(f"corporate_loans (proxy: due from customers) among cantonal and regional sample banks: "
          f"{banks.loc[users, 'corporate_loans'].sum() / cr.corporate_loans.sum():.3f}")


if __name__ == "__main__":
    main()
