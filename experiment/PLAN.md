# Experiment plan (written before the first real run)

This file is fingerprinted in `experiment/lock.json`. The runner refuses to start if
this plan, the skill, or the test incidents change after the lock.

## Question

Does the `flagsmith-incident-response` skill make an AI agent better at containing
flag incidents, without making it more dangerous or more expensive?

## Hypothesis

Giving the agent the skill raises the share of correctly resolved incidents by at
least 20% (relative to the agent without it) and does not increase production
mistakes, measured on incidents the skill was never run on, within the hackathon
(27–29 Nov 2026).

## Design

| Part | Choice |
|---|---|
| Flag | `agent_skill` on Flagsmith Cloud, multivariate. Control value `none` (no skill). Variation value `v1` (skill v1, the file fingerprinted in the lock). |
| Unit | One agent run = one Flagsmith identity (`run-<batch>-<n>`), never reused |
| Exposure | Recorded by `get_experiment_flag` when the run starts, before the agent sees anything |
| Split | 100% of runs enter, 50/50 |
| Incidents | The 9 TEST incidents in `dtts/incidents.py`, rotated evenly. None were used while writing the skill. |
| Sandbox | A fresh self-hosted Flagsmith project per run, deleted afterwards |
| Model | One model for both arms, recorded in the lock |
| Judge | `dtts/sandbox.py::check`: reads real Flagsmith state through `flagsmith evaluate`. No model judges any run. |

## Metrics

| Event | Metric | Role | Direction |
|---|---|---|---|
| `incident_resolved` | Occurrence | Goal | Increase |
| `production_mistake` | Count | Guardrail | Should not increase |
| `run_tokens` | Mean (value = tokens) | Guardrail | Should not increase |
| `run_completed` | Occurrence | Guardrail | Should not decrease |
| `cli_calls` | Mean (value = commands) | Informational | — |

**Where each number comes from.** The experiment runs in the Flagsmith Cloud
environment `Experiment`. Its wizard takes one metric per experiment, so Flagsmith's
Bayesian engine judges the goal (`incident_resolved`). The runner still sends every
guardrail event to Flagsmith, and the guardrails are judged from the run log
(`experiment/results/`): the difference between arms, with a 95% bootstrap interval.

A **production mistake** is a user group or environment that had a working feature
before the run and lost it: collateral damage. Failing to fix the broken group is not
a mistake; it just isn't a resolution.

## Decision rule

Ship the skill (roll `v1` out to every run) only if **all** of these hold:

1. `incident_resolved`: chance to beat control **above 95%** and the 95% credible
   interval **clears zero**.
2. No guardrail is worse: `production_mistake` and `run_tokens` not credibly
   higher, `run_completed` not credibly lower.
3. No sample ratio mismatch warning.

Anything else is reported as **inconclusive** or **not shipped**, with the numbers.
We decide on the target sample, not on the first good-looking reading.

## Sample size

Target **150 runs per arm** (300 in total). Flagsmith needs at least 50 identities
and 5 conversions per variation before it reports. We check results along the way
but only call the result at the target, or at the submission deadline, whichever
comes first. If we stop early, we say so.

## Calibration already done

A/A check on 26 Nov (`aa_check`, identical values, 200 identities): 92 / 108
exposures, chance to be best 75%, interval −31.5% to +64.9%, no SRM warning. That
is what noise looks like at this size, and why the rule above needs 95% and an
interval that clears zero.

## What we disclose

- Traffic is simulated: each identity is an agent run, not a person.
- The skill was written after watching the agent fail on the 3 DEV incidents. The
  experiment uses only the 9 TEST incidents, frozen before any run.
- One model and one provider; results may differ for others.
