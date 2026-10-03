"""Smoke experiment for the theory module. Prints a table; no figure claims."""
import numpy as np
from financeos.theory.one_factor import ToyConfig, adoption_sweep

if __name__ == "__main__":
    for gamma in (1.0, 2.0, 3.0):
        for sigma_a in (0.75, 0.6):
            cfg = ToyConfig(n_draws=150, n_borrowers=1000, firesale_convexity=gamma, firesale_scale=2.0,
                            sigma_shared=sigma_a)
            r = adoption_sweep(cfg, np.linspace(0, 1, 6), seed=1)
            best = r["alpha"][np.argmin(r["mean_system_loss"])]
            mean = np.round(r["mean_system_loss"], 4)
            print(f"gamma={gamma} sigma_A={sigma_a} argmin_alpha={best:.1f} mean={mean}")
