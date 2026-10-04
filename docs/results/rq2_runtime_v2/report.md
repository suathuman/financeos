# rq2 runtime extrapolation `rq2_runtime_v2` - generated, do not edit

Git `e366b5a`, 2026-10-04T21:12:25 UTC. Measured per-shock seconds per run from `docs/results/pilot_v1` (git ca4ad38, Intel(R) Xeon(R) Processor @ 2.10GHz, 4 workers); config `experiments/configs/rq2_confirmatory.yaml` (draft, not frozen). Local columns ASSUME the same per-core speed; measure with `make timing`. The bootstrap summaries are scaled linearly (ASSUMPTION, `experiments.runtime`).

| target | note | runs | cpu_hours_runs | cpu_hours_summary_assumed_linear | wall_hours_measuring_machine_4_workers | wall_hours_4_cores_same_per_core_speed_ASSUMED | wall_hours_8_cores_same_per_core_speed_ASSUMED | wall_hours_16_cores_same_per_core_speed_ASSUMED |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rq2 grid as configured | rho_A x alpha x accuracy_gain x shock.type x theta = 11x11x5x4x2; 200 seeds | 2.226e+07 | 58.59 | 3.039 | 15.46 | 15.46 | 7.731 | 3.865 |
| variant primary_base_tier | 1000 seeds; sweep shock.type 3 x alpha 11 | 7.59e+05 | 1.983 | 0.1038 | 0.5236 | 0.5236 | 0.2618 | 0.1309 |
| variant sensitivity_beta_spread_base_tier | 1000 seeds; sweep beta_spread 2 x shock.type 3 x alpha 11 | 1.518e+06 | 3.966 | 0.2077 | 1.047 | 1.047 | 0.5236 | 0.2618 |
| total | sum of the rows above | 2.454e+07 | 64.54 | 3.351 | 17.03 | 17.03 | 8.516 | 4.258 |

