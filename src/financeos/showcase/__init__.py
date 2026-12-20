"""Presentation layer (ADR-0091): reads committed artifacts, builds figures, runs labelled live demos.

Nothing here changes the science. Every number shown comes from a committed file under `docs/results/`,
`docs/outputs/`, `data/external/` or from an engine / theory call made at display time (labelled
"exploratory, not a result"). Simulated outcomes are only shown in aggregate
(no per-bank outcome, Hard Rule 6).
"""
