# Don't Trust the Skill

**We A/B tested an AI incident skill with Flagsmith before letting it near production.**

At 2 AM, checkout breaks for customers on old Android phones. An AI agent can fix it in
seconds, or switch checkout off for every customer. We gave an agent a Flagsmith
incident skill, let a Flagsmith experiment decide whether it ships, and ran
**307 real agent runs on 9 incidents the skill had never seen**.

| | Without the skill | With the skill |
|---|---|---|
| Incidents resolved | 92 / 157 (59%) | **150 / 150 (100%)** |
| Runs that hurt users who were fine | 41 | **0** |
| Tokens per run | 31,948 | **9,841 (−69%)** |

Pre-registered decision rule: **ship**. *(Numbers from [`experiment/results/summary.md`](experiment/results/summary.md), generated from the committed run log.)*

> **Live results:** _link_ · **Demo video (3 min):** _link_ · **Skill (Track 04):** [`skill/flagsmith-incident-response`](skill/flagsmith-incident-response/SKILL.md)

---

## The problem

Feature flags are the 2 AM kill switch, and the wrong flip is expensive. In 2012,
Knight Capital's new code **repurposed an old flag**; in the first 45 minutes of
trading its router sent more than 4 million orders while trying to fill 212 customer
orders, and the firm lost more than $460 million
([SEC](https://www.sec.gov/news/press-release/2013-222)).

Now AI agents are being handed those switches. In July 2025 an AI coding agent
deleted a live production database **during a code freeze**
([Fortune](https://fortune.com/2025/07/23/ai-coding-tool-replit-wiped-database-called-it-a-catastrophic-failure/)).

Teams are starting to give agents *skills*: packaged instructions for jobs like
incident response. A skill sounds safer. **Does it actually make the agent safer?**
Nobody should ship one on a hunch. So we tested one the way you test any feature:
behind a flag, in a Flagsmith experiment, with a rule written before the data.

We saw the danger before we built anything. In our first look, an agent without the
skill was handed "checkout crashes on Android 9 and older" **three times, and
switched checkout off for every customer three times out of three**.

## What we built

1. **The skill** ([`skill/flagsmith-incident-response`](skill/flagsmith-incident-response/SKILL.md)),
   built on the Flagsmith CLI. It finds the flag, **checks the blast radius before
   touching anything** (segments, rules, existing overrides), picks the narrowest
   change, confirms with `--yes` only then, **verifies both sides** with
   `flagsmith evaluate`, and leaves a report with the rollback command.
2. **The experiment.** Each agent run is one Flagsmith identity. The multivariate
   flag `agent_skill` on Flagsmith Cloud decides whether the run gets the skill
   (`none` or `v1`) and records the exposure. The agent then works a planted incident
   in a **fresh self-hosted Flagsmith project**, using only the Flagsmith CLI.
3. **The judge is code, not a model.** [`dtts/sandbox.py`](dtts/sandbox.py) reads the
   real end state with `flagsmith evaluate` and sends the outcome back to Flagsmith as
   events: `incident_resolved`, `production_mistake`, `run_tokens`, `run_completed`.

```
runner ──> Flagsmith Cloud: agent_skill = none | v1  (exposure)
   │
   └─> agent (+ skill if v1) ──flagsmith CLI──> self-hosted Flagsmith (fresh project per run)
                                                      │
               Flagsmith Cloud <── events ── checker reads real state (flagsmith evaluate)
```

**The model proposes; real Flagsmith state decides.** Nobody types in a success rate.

## The result

![Share of incidents resolved, by incident type](docs/figures/resolved_by_type.svg)

The skill matters exactly where the blast radius matters: on **segment** incidents
(the fault hits one group of users) the agent without the skill resolved 20 of 72;
with the skill, 61 of 61. On **environment-only** incidents both arms got every one
right.

![Tokens used per run](docs/figures/tokens_per_run.svg)

_Full tables, intervals and checks: [`experiment/results/summary.md`](experiment/results/summary.md)._

**Flagsmith's verdict:** _screenshot of the experiment page_

**Flagsmith and our log agree** _(to be filled from the dashboard)_:

| | Flagsmith dashboard | Run log | Why they differ |
|---|---|---|---|
| Exposures without skill | _ | 157 | run 0055: exposure recorded, then a sandbox error, so no outcome |
| Exposures with skill | _ | 150 | a network outage stopped batch 3; run 0077's events may not have reached Flagsmith |
| Resolved without / with | _ | 92 / 150 | the same two runs |

## Before we tested the skill, we tested our test

An **A/A check** on identical values ("same" vs "same", 200 identities): exposures
92 / 108, chance to be best 75%, credible interval −31.5% to +64.9%, no sample ratio
warning. The dashboard still said *"Consider rolling out Variant_1"*. That is what
noise looks like, and why our rule needs **95% and an interval that clears zero**.

_screenshot of the A/A page_

## The scorecard, answered

| Criterion | Where it is |
|---|---|
| **Use of Flagsmith** | The flag *is* the mechanism: it decides which skill version each run gets, records the exposure, and rolls the winner out (and can switch a bad skill off). Experimentation judges the goal; self-hosted Flagsmith is the sandbox; the CLI is the agent's only tool. |
| **Impact** | Teams are giving agents production access. This is a way to decide, with evidence, whether an agent skill is safe to ship, and a tested skill for the most dangerous flag job there is. |
| **Creativity** | An A/B test where the users are AI agents and the metric is damage to real users, judged by real Flagsmith state. |
| **Demo video** | _link_ |
| **Track 01: clear hypothesis** | [`experiment/PLAN.md`](experiment/PLAN.md), frozen by [`experiment/lock.json`](experiment/lock.json) before the first run |
| **Track 01: versions behind a flag** | `agent_skill`: `none` vs `v1` |
| **Track 01: metric from real events** | `incident_resolved` from real agent runs, checked on real Flagsmith state |
| **Track 01: results you can explain** | Flagsmith's numbers, our run log and the reconciliation table above |
| **Track 04: completes the whole job** | Find, check blast radius, contain, verify both sides, report with rollback |
| **Track 04: token efficiency** | Measured over 150 runs: 9,841 tokens per run, 69% fewer than without the skill |
| **Track 04: creative use of the CLI** | `segment get` and `flag list --feature` for the blast radius, `flag disable --segment`, `evaluate --trait` to verify both sides |
| **Track 04: safety around production changes** | `--yes` only after the blast-radius check; stop and ask when no segment fits; 0 production mistakes in 150 runs |

## Remove Flagsmith and it collapses

| Without Flagsmith | What breaks |
|---|---|
| No `agent_skill` flag | Nothing decides which run gets the skill; no way to roll it out or switch it off |
| No Experimentation | No exposures, no Bayesian verdict, no A/A check |
| No self-hosted Flagsmith | No sandbox: nothing real for the agent to break or fix |
| No Flagsmith CLI | The agent has no tool, and the checker has nothing to read |

## How the experiment stays honest

- **Written before the data.** [`experiment/PLAN.md`](experiment/PLAN.md): hypothesis,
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
  explained above.

## Run it

**Reproduce every number from the committed data (no keys, about a second):**
```bash
python3 -m experiment.analyze
```

**Run the experiment yourself:** self-hosted Flagsmith in Docker, a Flagsmith Cloud
environment with the `agent_skill` flag, and a model key. Step by step:
[`preflight/README.md`](preflight/README.md). Then:
```bash
python3 -m dtts.selftest test        # prove the checker (no model)
python3 -m experiment.run run --n 6 --dry   # try the pipeline
python3 -m experiment.run run --n 100       # real runs (Flagsmith assigns each arm)
```

## Repository

| Path | What |
|---|---|
| `skill/flagsmith-incident-response/` | The Agent Skill (Track 04) |
| `dtts/incidents.py` | 3 dev and 9 test incidents, each with its expected end state |
| `dtts/sandbox.py` | Seeds the sandbox, runs the agent, checks real state |
| `experiment/run.py` | The runner: Flagsmith assigns, the agent works, events go back |
| `experiment/analyze.py` | Every number and figure in this README |
| `experiment/PLAN.md`, `lock.json` | The plan, frozen before the first run |
| `experiment/results/` | Every run, one JSON line each |
| `preflight/` | Setup and the first tests (headroom, A/A) |

## Limits, stated plainly

- **Simulated traffic:** each identity is an agent run, not a person (allowed by the
  rules, and the point of the experiment).
- **One model** (`gpt-6-luna`, reasoning off) and **9 incidents**. "100%" means all
  150 runs on these incidents with this model, not "the skill never fails".
- The skill was written after seeing the 3 dev incidents; that is why the experiment
  uses only the 9 test incidents.
- Runs went one at a time because self-hosted Flagsmith allowed one project at a time.

## Built for Toggle Wars

Built during Toggle Wars (26–29 Nov 2026) for **Track 01, Test Something Real** and
**Track 04, Flagsmith Agent Skills**. AI tools used: an AI assistant (Claude) helped
plan, write and review the code and docs; every number comes from the committed run
log. No keys are in the repository: they live in environment variables (see
`preflight/.env.example`).
