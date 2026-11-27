**Decision (rule in experiment/PLAN.md): SHIP**

| | Without skill | With skill v1 | Difference (95% interval) |
|---|---|---|---|
| Runs | 157 | 150 | split check p = 0.69 |
| **Incidents resolved** (goal) | 92/157 (59%) | 150/150 (100%) | lift +70% (+50% to +96%), chance to beat control 100.0% |
| Production mistakes per run (guardrail) | 0.45 | 0.00 | -0.45 (-0.57 to -0.33) |
| Runs with at least one mistake | 41 | 0 | |
| Tokens per run (guardrail) | 31,948 | 9,841 | -22,107 (-23,834 to -20,477) |
| Runs completed (guardrail) | 72% | 100% | +28% (+21% to +35%) |
| CLI commands per run | 15.0 | 7.9 | -7.1 (-7.7 to -6.5) |

| Incident type | Without skill | With skill v1 |
|---|---|---|
| environment | 17/17 | 14/14 |
| noop | 13/21 | 18/18 |
| rollout | 13/17 | 19/19 |
| segment | 20/72 | 61/61 |
| segment-lookalike | 14/15 | 19/19 |
| segment-multi-env | 15/15 | 19/19 |

Checks: goal_chance_above_95 yes, goal_interval_clears_zero yes, mistakes_not_credibly_higher yes, tokens_not_credibly_higher yes, completed_not_credibly_lower yes, no_sample_ratio_mismatch yes
