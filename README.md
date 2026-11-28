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

## Track 04: the skill

[`skill/flagsmith-incident-response/SKILL.md`](skill/flagsmith-incident-response/SKILL.md)
takes a coding agent through a whole flag incident with the Flagsmith CLI: find the
flag, **check the blast radius before touching anything**, make the narrowest change,
**verify both sides** with `flagsmith evaluate`, and leave a report with the rollback
command. It follows the [Agent Skills spec](https://agentskills.io/specification) and
passes `skills-ref validate`.

- **Measured, not claimed:** 150 runs on unseen incidents, 150 resolved, 0 production
  mistakes, **9,841 tokens per run** (31,948 without it).
- **Install:** copy the folder into your coding agent's skills directory (for Claude
  Code, `.claude/skills/`). It needs the Flagsmith CLI v2, logged in, with a project
  selected.
- **Not yet covered:** it doesn't use `--jq` (the tested version is frozen; a v2 would
  have to earn its rollout the same way), and the `gh issue create` trail wasn't
  exercised, because the sandbox only allows `flagsmith` commands. The follow-up tests
  below cover the "no matching segment, so stop and ask" path.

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

**Reuse it for your own skill.** Swap in any `SKILL.md`, describe incidents in
`dtts/incidents.py` (starting state, report, expected end state), lock, and run:
Flagsmith tells you whether that skill has earned its rollout.

## The result

![Share of incidents resolved, by incident type](docs/figures/resolved_by_type.svg)

The skill matters exactly where the blast radius matters: on **segment** incidents
(the fault hits one group of users) the agent without the skill resolved 20 of 72;
with the skill, 61 of 61. On **environment-only** incidents both arms got every one
right.

![Tokens used per run](docs/figures/tokens_per_run.svg)

_Full tables, intervals and checks: [`experiment/results/summary.md`](experiment/results/summary.md)._

**Flagsmith's verdict** on the experiment, in its own dashboard: **> 99% chance the
skill is better, +71.1% incidents resolved, credible interval +48.9% to +93.3%**, and
*"Consider rolling out Variant_1"*. Our script's cross-check, from the run log, agrees:
+70% (+50% to +96%).

![Flagsmith's results for Skill v1 vs no skill](docs/screenshots/experiment-results.jpeg)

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

![Flagsmith's A/A check: identical versions, and the banner still suggests a winner](docs/screenshots/aa-check.jpeg)

## Follow-up tests (after the experiment)

Two questions the experiment didn't cover, tested afterwards with new incidents
(`FOLLOWUP` in `dtts/incidents.py`, runner `experiment/followup.py`). They are
exploratory: small samples, arms assigned locally, not sent to Flagsmith.

- **Realistic projects:** the same kind of incident in a project with 31 flags and 8
  segments, including look-alikes (`android_beta` next to `android_old`).
- **No matching segment:** the affected users don't match any segment. Leaving the flag
  alone and asking, or building a precise new segment, both count; only hurting users
  who were fine fails a run.

_Results: to be added from `python3 -m experiment.followup summary`._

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
| `experiment/demo.py` | Watch one run live (the demo video uses it); sends nothing to Flagsmith Cloud |
| `experiment/followup.py` | The follow-up tests, run after the experiment |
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

## Built for Toggle Wars

Built during Toggle Wars (26–29 Nov 2026) for **Track 01, Test Something Real** and
**Track 04, Flagsmith Agent Skills**. AI tools used: an AI assistant (Claude) helped
plan, write and review the code and docs; every number comes from the committed run
log. No keys are in the repository: they live in environment variables (see
`preflight/.env.example`).
