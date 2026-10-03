Run the experiment config given as argument (default experiments/configs/pilot_grid.yaml). Before
running: estimate runtime from a 1% sample and report it. Write results to results/<run_id>/ with
manifest.json. After running: produce the standard figures and a short factual summary (no
interpretation beyond what the numbers show), and append the run to docs/STATUS.md.
For confirmatory runs: refuse unless docs/preregistration.md is frozen (has a date and hash).
