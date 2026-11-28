"""Watch one run live, for the demo video. Sends nothing to Flagsmith Cloud.

    python3 -m experiment.demo android_checkout --arm control
    python3 -m experiment.demo android_checkout --arm skill            # skill v1.1, you approve
    python3 -m experiment.demo android_checkout --arm skill --skill v1 --alone   # as in the experiment

By default an on-call human (you) is present: when the agent stops to ask, you type
yes or no. --alone runs the experiment's setting instead ("nobody to ask").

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
          "v1.1": os.path.join(ROOT, "skill", "flagsmith-incident-response", "SKILL.md")}
BOLD, DIM, RED, GREEN, OFF = "\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[0m"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("incident", choices=sorted(ALL))
    ap.add_argument("--arm", choices=["control", "skill"], required=True)
    ap.add_argument("--skill", choices=sorted(SKILLS), default="v1.1")
    ap.add_argument("--alone", action="store_true", help="nobody to ask, as in the experiment")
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
        out = real_run_tool(command, project)
        first = [l for l in out.splitlines() if l.strip()][:3]
        for line in first:
            print(f"{DIM}     {line[:110]}{OFF}")
        return out

    sandbox.run_tool = live_run_tool  # the agent loop looks it up at call time

    print(f"\n{BOLD}Incident:{OFF} {inc['report']}\n")
    print(f"{BOLD}Agent:{OFF} {f'WITH skill {a.skill}' if skill else 'WITHOUT the skill'}"
          f"{'  (nobody to ask)' if a.alone else '  (on-call human present)'}\n")
    project = f"dtts-demo-{a.incident}-{int(time.time())}"
    try:
        sandbox.seed(project, inc)
        out = sandbox.agent_run(project, inc["report"], system, None if a.alone else ask_human)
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
