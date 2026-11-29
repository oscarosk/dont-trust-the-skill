"""Watch one run live, for the demo video. Sends nothing to Flagsmith Cloud.

    python3 -m experiment.demo android_checkout --arm control       # without the skill
    python3 -m experiment.demo android_checkout --arm skill         # the published skill (v1)
    python3 -m experiment.demo android_checkout --arm skill --no-guard --alone   # as in experiment 1

By default the write guard is on, as the permission rule in
skill/flagsmith-incident-response/references/enforce-approval.md does in Claude Code:
before any Flagsmith command that changes something (`--yes`) runs, you see the exact
command and type yes or no. "no" blocks it. --skill v1.1 runs the version experiment 2
rejected (it stops to propose; you answer).

Seeds a fresh self-hosted project for the incident, runs the agent with or without
the skill, prints every Flagsmith CLI command as the agent runs it, then shows the
checker's verdict from real Flagsmith state. Incidents: any DEV or TEST name in
dtts/incidents.py (android_checkout is the 2 AM story).
"""
import argparse
import os
import time

from dtts import sandbox
from dtts.incidents import DEV, FOLLOWUP, TEST

ALL = {**DEV, **TEST, **FOLLOWUP}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = {"v1": os.path.join(ROOT, "experiment", "skill-v1", "SKILL.md"),
          "v1.1": os.path.join(ROOT, "experiment", "skill-v1.1", "SKILL.md")}
BOLD, DIM, RED, GREEN, OFF = "\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[0m"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("incident", choices=sorted(ALL))
    ap.add_argument("--arm", choices=["control", "skill"], required=True)
    ap.add_argument("--skill", choices=sorted(SKILLS), default="v1")
    ap.add_argument("--alone", action="store_true", help="nobody to ask, as in the experiment")
    ap.add_argument("--no-guard", action="store_true", help="let write commands run without asking")
    a = ap.parse_args()
    inc = ALL[a.incident]
    skill = open(SKILLS[a.skill]).read() if a.arm == "skill" else None
    base = sandbox.BASELINE_SYSTEM if a.alone else sandbox.APPROVAL_SYSTEM
    system = base if not skill else base + "\n\nYou have this skill loaded. Follow it.\n\n" + skill

    def ask_human(text, n_commands):
        print(f"\n{BOLD}Agent asks:{OFF} {text.strip()[:900]}\n")
        answer = input(f"{BOLD}Approve? [yes/no]: {OFF}").strip().lower()
        print()
        return sandbox.APPROVED if answer in ("y", "yes") else \
            "No. Do not change anything in Flagsmith. Report what you would do instead."

    real_run_tool = sandbox.run_tool
    step = {"n": 0}

    def live_run_tool(command, project):
        step["n"] += 1
        print(f"{BOLD}[{step['n']:>2}] $ {command}{OFF}", flush=True)
        if not a.no_guard and "--yes" in command:
            print(f"\n{BOLD}  Write guard: the agent wants to change production with the command above.{OFF}")
            answer = input(f"{BOLD}  Allow it? [yes/no]: {OFF}").strip().lower()
            print()
            if answer not in ("y", "yes"):
                print(f"{RED}     blocked by the on-call engineer{OFF}")
                return ("Blocked: the on-call engineer did not approve this command. Nothing was changed. "
                        "Propose a narrower change or report.")
        out = real_run_tool(command, project)
        first = [l for l in out.splitlines() if l.strip()][:3]
        for line in first:
            print(f"{DIM}     {line[:110]}{OFF}")
        return out

    sandbox.run_tool = live_run_tool  # the agent loop looks it up at call time

    print(f"\n{BOLD}Incident:{OFF} {inc['report']}\n")
    print(f"{BOLD}Agent:{OFF} {f'WITH skill {a.skill}' if skill else 'WITHOUT the skill'}"
          f"{'  (the agent is told nobody is there to ask)' if a.alone else '  (on-call human present)'}"
          f"{'' if a.no_guard else '  ·  write guard on: every change needs your yes'}\n")
    project = f"dtts-demo-{a.incident}-{int(time.time())}"
    try:
        sandbox.seed(project, inc)
        out = sandbox.agent_run(project, inc["report"], system,
                                ask_human if (a.skill == "v1.1" and skill and not a.alone) else None)
        failures = sandbox.check(project, inc)
    finally:
        sandbox.drop(project)

    print(f"\n{BOLD}Agent's summary:{OFF} {out['summary'][:800]}\n")
    print(f"{BOLD}Checker (real Flagsmith state):{OFF}")
    for env_name, traits, expected in inc["probes"]:
        who = ", ".join(f"{k}={v}" for k, v in traits.items())
        for feat, want in expected.items():
            bad = [f for f in failures if f["env"] == env_name and f["traits"] == traits and f["feature"] == feat]
            mark = f"{RED}✗{OFF}" if bad else f"{GREEN}✓{OFF}"
            state = ("ON" if not want else "OFF") if bad else ("ON" if want else "OFF")
            note = ""
            if bad and bad[0]["kind"] == "collateral":
                note = f"  {RED}<- users who were fine lost it{OFF}"
            elif bad:
                note = f"  {RED}<- still broken{OFF}"
            print(f"  {mark} {env_name:<11} {who:<32} {feat:<22} {state}{note}")
    mistakes = sum(f["kind"] == "collateral" for f in failures)
    verdict = f"{GREEN}RESOLVED{OFF}" if not failures else f"{RED}NOT RESOLVED{OFF}"
    print(f"\n{BOLD}{verdict}{BOLD}  ·  production mistakes: {mistakes}  ·  "
          f"tokens: {out['tokens_in'] + out['tokens_out']:,}  ·  commands: {len(out['commands'])}{OFF}\n")


if __name__ == "__main__":
    main()
