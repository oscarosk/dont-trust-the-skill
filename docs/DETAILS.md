# Don't Trust the Skill: the details

Everything behind the [README](../README.md), for anyone who wants to check it.

## Experiment 1 in full

### Flagsmith and our log, side by side

| | Flagsmith dashboard | Our run log |
|---|---|---|
| Runs without the skill | 167 exposures, 58.1% resolved | 157 runs with an outcome, 59% resolved |
| Runs with the skill | 160 exposures, 99.4% resolved | 150 runs, 100% resolved |

The two records differ by 19 runs, and here is why. A network outage crashed batch 3
at run 78. Our runner had already queued that batch's remaining runs, and they kept
running in the background until we stopped it, so about 19 runs reported to Flagsmith
but never reached our log. (We have since fixed the runner: a crash now cancels every
queued run.) Those runs follow the same pattern, and one of them, run 0077, is why the
skill shows 159 of 160 in Flagsmith: its result was lost in the outage. One more run,
0055, hit a sandbox error after its exposure and has no outcome in our log. **Both
records reach the same decision by a wide margin.**

### Is it just the turn limit?

Every run had the same budget of 15 turns, set before any run. 28% of runs without
the skill hit it; every run with the skill finished, in about 8 commands. So we split
the runs without the skill:

| Runs without the skill | Runs | Resolved | Hurt users who were fine |
|---|---|---|---|
| Finished within the limit | 113 | 80 (71%) | 31 (27%) |
| Hit the 15-turn limit | 44 | 12 (27%) | 10 |
| **All runs with the skill** | **150** | **150 (100%)** | **0** |

Even the runs that finished normally got 29% wrong, and more than a quarter of them
switched a feature off for people who were fine. Extra turns can't undo damage
already done.

## Before we tested the skill, we tested our test

An **A/A check** on identical values ("same" vs "same", 200 identities): exposures
92 / 108, chance to be best 75%, credible interval −31.5% to +64.9%, no sample ratio
warning. The dashboard still said *"Consider rolling out Variant_1"*. That is what
noise looks like, and why our rule needs **95% and an interval that clears zero**.

![Flagsmith's A/A check: identical versions, and the banner still suggests a winner](screenshots/aa-check.jpeg)

## Follow-up tests (after the experiments)

Two questions the experiments didn't cover, tested afterwards with the published skill
(v1) against no skill, in experiment 1's setting (nobody to ask). Runner
`experiment/followup.py`; every run in `experiment/followup/`. Exploratory: 4 runs per
arm per question, arms assigned locally, not sent to Flagsmith.

| Question | | No skill | With the skill |
|---|---|---|---|
| **Realistic projects:** 31 flags, 8 segments, look-alikes (`android_beta` next to `android_old`) | resolved | 2 / 4 | **4 / 4** |
| | runs that hurt users | 1 | **0** |
| **No matching segment:** the affected users fit no segment | resolved | 2 / 4 | 1 / 4 |
| | runs that hurt users | 2 | **3** |
| All 16 runs | tokens per run | 48,203 | 35,781 |

**On large projects the skill holds up.** **Where no segment matches, it does not help,
and may make things worse**: its table says "change nothing, report and ask", but in 3
of 4 runs the agent changed something anyway and took a feature away from users who
were fine (no skill: 2 of 4). Four runs per arm can't show it is worse, but it is
clearly not better. This is the case where the approval rule matters most: with the
permission rule, the on-call engineer sees the exact command before it runs. Fixing it
is the first job for the next version of the skill, and that version will have to earn
its rollout like the others.

On one incident (`scale_beta_reorder`) the skill used more tokens than no skill (69k
and 93k against 38k and 71k); across all 16 runs it used fewer.

### Other models (follow-up, after the experiments)

The 9 test incidents again, skill (v1) against no skill, nobody to ask, 2 runs per
incident per arm. Arms assigned locally; not sent to Flagsmith. The Claude path of the
harness was checked with 2 runs first (kept in `experiment/tuning/`).

| Model | No skill: resolved | Skill: resolved | No skill: tokens/run | Skill: tokens/run |
|---|---|---|---|---|
| `claude-haiku-5-5` | 11 / 18 | 15 / 18 | 54,468 | 17,589 |
| `gpt-4.1` | 4 / 18 | 15 / 18 | 20,434 | 8,733 |

Runs that hurt users: Claude 1 without the skill, 0 with it; `gpt-4.1` 0 and 0. With
the skill, both models failed `kolkata_autopay` in both runs: the fix is needed in
Production and Development, and neither model got both right. Without the skill, Claude
solved it 2 of 2 and `gpt-4.1` 1 of 2.

## How the experiment stays honest

- **Events that really arrive.** Our first test runs, before the experiment, lost events: with the Python SDK's
  `max_buffer_items=1`, and without flushing before exit, events never reached
  Flagsmith. The runner now uses the default buffer, calls `flush_events()` after each
  run and `close()` at the end, and we checked the counts against Flagsmith's
  exposures (reconciliation above).
- **Written before the data.** [`experiment/PLAN.md`](../experiment/PLAN.md): hypothesis,
  metrics, decision rule, target (150 runs per arm).
- **Frozen.** `python3 -m experiment.run lock` fingerprints the skill, the test
  incidents and the plan. The runner refuses to start if any of them changes.
  The lock was committed before the first real run.
- **Held-out incidents.** The skill was written after watching the agent fail on 3
  *dev* incidents. The experiment uses only the 9 *test* incidents, never seen by the
  skill.
- **The checker is proven first.** `python3 -m dtts.selftest test`: for every incident
  the untouched state fails, the right fix passes, the naive fix fails (27 of 27).
- **Every run is kept**, including a network outage and one sandbox error, both
  explained in Experiment 1 in full.

## Repository

| Path | What |
|---|---|
| `skill/flagsmith-incident-response/` | The Agent Skill (Track 04), v1.1 |
| `experiment/skill-v1/` | The exact v1 the experiment tested, frozen by `lock.json` |
| `dtts/incidents.py` | 3 dev, 9 test and 4 follow-up incidents, each with its expected end state |
| `dtts/sandbox.py` | Seeds the sandbox, runs the agent, checks real state |
| `experiment/run.py` | The runner: Flagsmith assigns, the agent works, events go back |
| `experiment/analyze.py` | Every number and figure in this README |
| `experiment/demo.py` | Watch one run live (the demo video uses it); sends nothing to Flagsmith Cloud |
| `experiment/replay.py` | Replay any recorded run offline, no keys |
| `docs/` | The live results page with the run viewer (GitHub Pages) |
| `experiment/followup.py` | The follow-up tests, run after the experiment |
| `experiment/analyze2.py`, `PLAN-2.md`, `lock-2.json`, `results-2/` | Experiment 2 (v1.1 vs v1): analysis, plan, lock, every run; `results-2/pilot/` holds the 20 pilot runs |
| `experiment/tuning/` | The runs used to check v1.1's wording, on the 3 dev incidents only |
| `experiment/skill-v1.1/` | The v1.1 that experiment 2 tested and rejected (same sha256 as `lock-2.json`) |
| `skill/flagsmith-incident-response/references/` | How to enforce the approval step in the agent's permissions |
| `experiment/PLAN.md`, `lock.json` | The plan, frozen before the first run |
| `experiment/results/` | Every run, one JSON line each |
| `preflight/` | Setup and the first tests (headroom, A/A) |

## Limits in full

- **Simulated traffic:** each identity is an agent run, not a person (allowed by the
  rules, and the point of the experiment).
- **The experiments used one model** (`gpt-6-luna`, reasoning off) and **9 incidents**.
  "100%" means all 150 runs on these incidents with this model, not "the skill never
  fails". Follow-ups on `claude-haiku-5-5` and `gpt-4.1` (36 runs each) show the skill
  helps both (83% resolved vs 61% and 22% without), but not to 100%.
- The skill was written after seeing the 3 dev incidents; that is why the experiment
  uses only the 9 test incidents.
- **We wrote both the skill and the incidents.** What protects the result: the 9 test
  incidents were written after the skill and never used to change it; they were
  frozen before any run; they include types where a segment fix isn't the answer
  (environment-only, already fixed, two environments, look-alike features), and there
  the skill did at least as well: tied where both arms were already right, and better
  on already-fixed incidents (18/18 vs 13/21). The incident format is one short block of Python, so anyone
  can add their own and rerun.
- Runs went one at a time because self-hosted Flagsmith allowed one project at a time.

## Next step

Skill v2 (adding `--jq` to fetch only what the agent needs) goes behind the same flag
and has to beat v1 in its own experiment before it ships. Every version earns its
rollout.

