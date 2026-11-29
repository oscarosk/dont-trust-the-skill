# Don't Trust the Skill

**I A/B tested an AI incident skill with Flagsmith before letting it near production.**

At 2 AM, checkout breaks for customers on old Android phones. An AI agent can fix it in
seconds, or switch checkout off for every customer. I gave an agent a Flagsmith
incident skill, let a Flagsmith experiment decide whether it ships, and ran
**307 real agent runs on 9 incidents the skill had never seen**. Then I made the skill
"safer", ran a second experiment, and **it said no**: the safer version solved fewer
incidents, so it never shipped.

Flagsmith Cloud runs both experiments and ships the winner through one flag;
self-hosted Flagsmith in Docker is the real project every agent works on, through the
Flagsmith CLI.

| | Without the skill | With the skill |
|---|---|---|
| Incidents resolved | 92 / 157 (59%) | **150 / 150 (100%)** |
| Runs that hurt users who were fine | 41 | **0** |
| Tokens per run, measured from the model API | 31,948 | **9,841 (−69%)** |

Pre-registered decision rule: **ship**. Flagsmith Experimentation agreed, and the winner
was rolled out with the same flag. *(Numbers from [`experiment/results/summary.md`](experiment/results/summary.md),
generated from the committed run log.)*

| | |
|---|---|
| **Demo video (3 min)** | [Watch on YouTube](https://youtu.be/2NN2qUi5tgs) |
| **Watch any run, in your browser** | [oscarosk.github.io/dont-trust-the-skill](https://oscarosk.github.io/dont-trust-the-skill/) (live results page: pick a run and play it, no install, no account) |
| **Try it offline in 10 seconds** | `python3 -m experiment.replay` (replays a recorded run; no keys, no Docker) |
| **Pre-registration** | Experiment 1: [`PLAN.md`](experiment/PLAN.md), frozen by [`lock.json`](experiment/lock.json) at tag [`experiment-1-locked`](https://github.com/oscarosk/dont-trust-the-skill/tree/experiment-1-locked) (commit `8d04569`, 27 Nov 13:13 UTC); first real run 13:15 UTC. Experiment 2: [`PLAN-2.md`](experiment/PLAN-2.md) with its amendment, frozen by [`lock-2.json`](experiment/lock-2.json) (commit `fb81df6`, 28 Nov 14:19:52 UTC); first run 14:20:01 UTC |
| **The skill (Track 04)** | [`skill/flagsmith-incident-response`](skill/flagsmith-incident-response/SKILL.md): the tested v1, with approval enforced by the agent's permissions ([how](skill/flagsmith-incident-response/references/enforce-approval.md)) |
| **Every run** | [`experiment/results/`](experiment/results/), one JSON line per run |

**Why the users are AI agents, and how people use this.** The thing under test is how an
agent behaves with or without the skill, so each agent run is one user in the
experiment. The people it protects are the customers inside each incident: the checker
counts every group of them that lost a feature that was working. People use it in two ways:

- **An on-call engineer** installs the skill in their coding agent (Claude Code, Cursor and
  others) plus the permission rule. At 2 AM they paste the incident report; the agent finds
  the flag, checks who is affected, and shows them the one narrow Flagsmith command it
  wants to run. They type yes; it applies it, verifies both sides and leaves the rollback.
- **A platform team** that wants to roll out its own skill or prompt to its agents uses
  this harness the same way I did: put the new version behind a Flagsmith flag, run it
  against planted incidents, and ship it only if Flagsmith and the guardrails agree.

## Experiment 1: does the skill make the agent better?

![Share of incidents resolved, by incident type](docs/figures/resolved_by_type.svg)

The skill matters exactly where the blast radius matters: on **segment** incidents
(the fault hits one group of users) the agent without the skill resolved 20 of 72;
with the skill, 61 of 61. On **environment-only** incidents both arms got every one
right.

![Tokens used per run](docs/figures/tokens_per_run.svg)

No conversion rates are typed in anywhere. Every run is a full agent with tools, working
a real Flagsmith project through the CLI for up to 15 turns: not a single response, and
not a script. Every outcome is what it actually did, read back from real Flagsmith state
by the checker.

_Full tables, intervals and checks: [`experiment/results/summary.md`](experiment/results/summary.md)._

**Flagsmith's verdict** on the experiment, in its own dashboard: **> 99% chance the
skill is better, +71.1% incidents resolved, credible interval +48.9% to +93.3%**, and
*"Consider rolling out Variant_1"*. My script's cross-check, from the run log, agrees:
+70% (+50% to +96%).

![Flagsmith's results for Skill v1 vs no skill](docs/screenshots/experiment-results.jpeg)

Flagsmith and my log differ by a few runs (an outage, one sandbox error); both reach the same decision by a wide margin. The reconciliation, and a check that the result is not just the turn limit, are in [`docs/DETAILS.md`](docs/DETAILS.md).

**Shipped:** I ended the experiment in Flagsmith and rolled Variant_1 out with the same flag. Every new run now gets the skill, with no deploy.

### Is it just one model? No.

After the experiments I ran the same 9 test incidents, skill against no skill, on two
more models, including one from another family (follow-up tests, 36 runs each, arms
assigned locally; every run in `experiment/followup/`):

| Model | Family | Resolved: no skill → skill | Runs that hurt users | Tokens per run |
|---|---|---|---|---|
| `gpt-6-luna` (experiment 1, 307 runs) | OpenAI | 59% → **100%** | 41 → **0** | −69% |
| `claude-haiku-5-5` | Anthropic | 61% → **83%** | 1 → **0** | −68% |
| `gpt-4.1` (older, no reasoning) | OpenAI | 22% → **83%** | 0 → 0 | −57% |

The skill helped every model, the weakest one most, and cut tokens by 57–69% each time.
One weak spot showed up on both new models: `kolkata_autopay`, where the fix is needed
in Production **and** Development; with the skill neither model got both right
(0 of 2 on each). That is the next thing to fix.

## Experiment 2: I made the skill safer, and the experiment said no

v1 acts on its own. In a real incident a human is on call, and a production change
should wait for their yes. So I wrote **v1.1**: the same steps, split into two turns
(read and propose, then act only after a yes). My rule is that every version earns its
rollout, so v1.1 went through its own Flagsmith experiment against the shipped v1, on
the same flag, with a plan locked before the first run
([`experiment/PLAN-2.md`](experiment/PLAN-2.md)).

| | v1 (shipped) | v1.1 |
|---|---|---|
| Production left untouched until the human said yes | 11 / 82 (13%) | **54 / 62 (87%)** |
| Incidents resolved | **79 / 82 (96%)** | 50 / 62 (81%) |
| Runs that hurt users who were fine | 0 | 0 |

v1.1 was far safer (chance it beats v1 > 99%), but it resolved **15.7 points fewer
incidents** (95% interval −26.2 to −5.6): told to stop and propose, it sometimes
concluded no narrow fix existed and asked an open question instead. The plan said
v1.1 ships only if resolution is not credibly lower, so **v1 stays**, and I ended the
experiment keeping `v1` on the flag. _Every number: [`experiment/results-2/summary.md`](experiment/results-2/summary.md)._ Flagsmith experiments currently take one metric (confirmed by the Flagsmith team in
Discord), so Flagsmith judges the primary metric and the guardrails come from my committed log, as in experiment 1.

![Flagsmith's results for Skill v1.1 vs v1 (run 2)](docs/screenshots/experiment2-results.jpeg)

**What I do instead:** keep the skill that solves the incident, and put the human
approval where the agent can't skip it, in its permission settings
([`references/enforce-approval.md`](skill/flagsmith-incident-response/references/enforce-approval.md)).
Claude Code then shows every Flagsmith write command and waits for a yes. My demo
does the same: `python3 -m experiment.demo android_checkout --arm skill`.

Honest notes: the first 20 runs used a scripted human that approved anything; I caught
it, fixed the rule, disclosed it in the plan and restarted (pilot kept in
`experiment/results-2/pilot/`). I tuned v1.1's wording on the 3 dev incidents only
(`experiment/tuning/`). The scripted human approves only a `flag disable` proposal made
before any change.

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
Nobody should ship one on a hunch. So I tested one the way you test any feature:
behind a flag, in a Flagsmith experiment, with a rule written before the data.

I saw the danger before I built anything. In my first look, an agent without the
skill was handed "checkout crashes on Android 9 and older" **three times, and
switched checkout off for every customer three times out of three**.

## What I built

1. **The skill** ([`skill/flagsmith-incident-response`](skill/flagsmith-incident-response/SKILL.md)),
   built on the Flagsmith CLI. It finds the flag, **checks the blast radius before
   touching anything** (segments, rules, existing overrides), picks the narrowest
   change, confirms with `--yes` (the agent's permission settings make a human approve
   that exact command first),
   **verifies both sides** with `flagsmith evaluate`, and leaves a report with the
   rollback command.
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

## Track 04: the skill

[`skill/flagsmith-incident-response/SKILL.md`](skill/flagsmith-incident-response/SKILL.md)
takes a coding agent through a whole flag incident with the Flagsmith CLI: find the
flag, **check the blast radius before touching anything**, pick the narrowest change,
make it (a human approves the exact command through the agent's permissions), **verify both sides**
with `flagsmith evaluate`, and leave a report with the rollback command. It follows the
[Agent Skills spec](https://agentskills.io/specification) and passes `skills-ref validate`.

- **Measured, not claimed:** the experiment ran v1 on 150 unseen incidents: 150 resolved,
  0 production mistakes.

  | Tokens | Count |
  |---|---|
  | The skill itself (`SKILL.md`, 82 lines) | about 730 |
  | Whole agent run with the skill: every token in and out, from the model API's own usage counts | **9,841 on average** (150 runs) |
  | Whole agent run without the skill | 31,948 on average (157 runs) |
  | The demo run in the video (29 Nov, write guard on) | 13,383, in 11 commands |

  The skill pays for itself: it costs about 730 tokens to load and saves about 22,000
  per incident, because the agent stops exploring. It does not use `--jq` yet; trimming
  CLI output with `--jq` is the next saving to measure.
- **Approval is enforced, not requested.** Experiment 2 showed that asking for approval
  in the skill's own words cost 15 points of accuracy, so the published skill is the
  tested v1, byte for byte (same sha256 as [`lock.json`](experiment/lock.json)), and
  [`references/enforce-approval.md`](skill/flagsmith-incident-response/references/enforce-approval.md)
  gives the Claude Code permission rule that makes a human approve every Flagsmith write.
  The rejected v1.1 is kept in [`experiment/skill-v1.1/`](experiment/skill-v1.1/SKILL.md).
- **Ready to merge** into Flagsmith's official skills repo: one folder, Agent Skills spec,
  passes `skills-ref validate`, MIT licensed, and it uses only the official Flagsmith CLI.
- **Install:** copy the folder into your coding agent's skills directory (for Claude
  Code, `.claude/skills/`). It needs the Flagsmith CLI v2, logged in, with a project
  selected.
- **Not yet covered:** it doesn't use `--jq`, and the `gh issue create` trail wasn't
  exercised, because the sandbox only allows `flagsmith` commands.

---

## The scorecard, answered

| Criterion | Where it is |
|---|---|
| **Use of Flagsmith** | The flag *is* the mechanism: it decides which skill version each run gets, records the exposure, and rolls the winner out (and can switch a bad skill off). Experimentation judges the goal; self-hosted Flagsmith is the sandbox; the CLI is the agent's only tool. |
| **Impact** | Teams are giving agents production access. This is a way to decide, with evidence, whether an agent skill is safe to ship, and a tested skill for the most dangerous flag job there is. |
| **Creativity** | An A/B test where the users are AI agents and the metric is damage to real users, judged by real Flagsmith state. |
| **Demo video** | [Watch on YouTube](https://youtu.be/2NN2qUi5tgs) |
| **Track 01: clear hypothesis** | [`experiment/PLAN.md`](experiment/PLAN.md), frozen by [`experiment/lock.json`](experiment/lock.json) before the first run |
| **Track 01: versions behind a flag** | `agent_skill`: `none` vs `v1` |
| **Track 01: metric from real events** | `incident_resolved` from real agent runs, checked on real Flagsmith state |
| **Track 01: results you can explain** | Flagsmith's numbers, my run log, and the reconciliation in [`docs/DETAILS.md`](docs/DETAILS.md) |
| **Track 01: ship the winner** | Experiment ended on Variant_1: the same `agent_skill` flag now serves `v1` to every new run, with no deploy |
| **Track 04: completes the whole job** | Find, check blast radius, pick the narrowest change, contain (after a human approves the command), verify both sides, report with rollback |
| **Track 04: token efficiency** | Measured over 150 runs: 9,841 tokens per run, 69% fewer than without the skill |
| **Track 04: creative use of the CLI** | `segment get` and `flag list --feature` for the blast radius, `flag disable --segment`, `evaluate --trait` to verify both sides |
| **Track 04: safety around production changes** | 0 production mistakes in 150 runs; blast radius checked before any write; rollback in every report. I tested approval-by-instruction in a second experiment (87% vs 13%, but −15.7 points resolved), so approval is enforced by the agent's permission rule instead |

## Remove Flagsmith and it collapses

| Without Flagsmith | What breaks |
|---|---|
| No `agent_skill` flag | Nothing decides which run gets the skill; no way to roll it out or switch it off |
| No Experimentation | No exposures, no Bayesian verdict, no A/A check |
| No self-hosted Flagsmith | No sandbox: nothing real for the agent to break or fix |
| No Flagsmith CLI | The agent has no tool, and the checker has nothing to read |

## Run it

**Reproduce every number from the committed data (no keys, about a second):**
```bash
python3 -m experiment.analyze        # every number, figure and the live page
python3 -m experiment.replay         # replay a recorded run in the terminal
```

**Run the experiment yourself:** self-hosted Flagsmith in Docker, a Flagsmith Cloud
environment with the `agent_skill` flag, and a model key. Step by step:
[`preflight/README.md`](preflight/README.md). Then:
```bash
python3 -m dtts.selftest test        # prove the checker (no model)
python3 -m experiment.run run --n 6 --dry   # try the pipeline
python3 -m experiment.run run --n 100       # real runs (Flagsmith assigns each arm)
```

## Limits, stated plainly

- **The users are agent runs, not people** (allowed by the rules, and the point: the agent is what I test).
- **The experiments used one model** (`gpt-6-luna`, reasoning off) and **9 test incidents**. "100%" means all
  150 runs on these incidents with this model, not "the skill never fails". Two more models (one from
  another family) were checked in smaller follow-ups: the skill helped both, but not to 100%.
- **I wrote both the skill and the incidents.** The 9 test incidents were written after the skill, frozen before
  any run, and never used to change it.
- **The on-call human in experiment 2 is scripted.**
- **Where it fails: when no segment matches the affected users.** In a small follow-up the agent with
  the skill still changed something and hurt users who were fine in 3 of 4 runs (no skill: 2 of 4). On
  large projects (31 flags, 8 segments) it held up: 4 of 4 resolved, no users hurt
  ([follow-up tests](docs/DETAILS.md#follow-up-tests-after-the-experiments)).

More detail, and how each limit is handled: [`docs/DETAILS.md`](docs/DETAILS.md#limits-in-full).

## Built for Toggle Wars

Built during Toggle Wars (26–29 Nov 2026) for **Track 01, Test Something Real** and
**Track 04, Flagsmith Agent Skills**.

**AI tools used, and how:**
- **Claude (AI assistant)** helped plan the experiments, write and review the code, the
  skill and the docs, and edit the demo video. I ran every command, read every result
  and made every decision myself.
- **`gpt-6-luna` (OpenAI API)** is the agent under test: the model that works each
  incident, with or without the skill. It never judges a run; the checker reads real
  Flagsmith state. The multi-model follow-ups also ran `claude-haiku-5-5` (Anthropic API)
  and `gpt-4.1` (OpenAI API) as the agent.
- **ElevenLabs** generated the demo video's voice-over from a script I wrote with Claude's help.
- Every number in this README comes from the committed run logs, through
  `experiment/analyze.py` and `analyze2.py`. No keys are in the repository: they live in environment variables (see
`preflight/.env.example`).
