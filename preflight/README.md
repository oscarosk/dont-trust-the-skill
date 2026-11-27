# Preflight tests

Four tests to run before building Don't Trust the Skill. They check that the
setup works, that the experiment wiring is honest, and that the agent without
the skill leaves room for the skill to win.

Run everything from this folder. About 45 minutes in total, most of it waiting.

## Once

```bash
# Flagsmith CLI
brew install Flagsmith/tap/flagsmith        # or: curl -fsSL https://get.flagsmith.com | sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                        # fill it in as you go; never commit it
chmod +x *.sh
```

## Test 0: is the machine ready?

```bash
set -a; source .env; set +a
./00_check.sh
```

It's fine to see MISSING for the keys you haven't made yet. Re-run it after each test below.

## Test 1: start self-hosted Flagsmith (the sandbox)

```bash
./01_selfhosted.sh
```

Follow the 4 manual steps it prints: sign up, create an organisation, create an
API key, fill in `.env`. Then run `./00_check.sh` again. The self-hosted lines
should be OK.

## Test 2: sandbox and checker self-test (no model, no cost)

```bash
python3 sandbox.py selftest
```

This seeds each planted incident in self-hosted Flagsmith with the CLI, applies
fixes, and checks the real state. **Pass = 9 lines that say "as expected".**
That proves the CLI can switch a flag off for one segment in one environment,
and that the checker can tell a right fix from a naive one.

## Test 3: A/A loop on Flagsmith Cloud

Set up the flag, metric and experiment as the top of `03_aa_cloud.py` describes,
then:

```bash
python3 03_aa_cloud.py
```

Wait 5–10 minutes, open the experiment, and click **Refresh results**.
**Pass = no winner:** chance to beat control somewhere between 5% and 95%, the
credible interval across zero, a split near 50/50, and no sample ratio mismatch
warning.

## Test 4: headroom (the go/no-go)

```bash
python3 sandbox.py headroom        # 3 incidents x 3 runs, agent WITHOUT the skill
```

| Baseline resolved | Meaning |
|---|---|
| 30–70% | Room for the skill to win. Build as planned. |
| above 70% | Too easy. Make the incidents harder. |
| most runs unfinished | Model too weak. Try a stronger one (`DTTS_MODEL=...`). |

**Anthropic or OpenAI:** set `DTTS_PROVIDER` in `.env` (`anthropic` is the
default, or `openai` with `OPENAI_API_KEY` and an OpenAI `DTTS_MODEL`). Pick one
and keep it for the whole project: both experiment arms must use the same model.

## Paste back

The full output of each test. For Test 3, also the numbers from the dashboard
(exposures per variation, chance to beat control, credible interval, any warning).

Add `--keep` to `selftest` or `headroom` to keep the projects for inspection.
