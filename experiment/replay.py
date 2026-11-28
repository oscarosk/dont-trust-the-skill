"""Replay a recorded run from the committed log. Offline: no Flagsmith, no model, no keys.

    python3 -m experiment.replay                       a run that hurt users, then the same incident with the skill
    python3 -m experiment.replay --incident recs_prod --arm control
    python3 -m experiment.replay --id run-1127-131500-0042
    python3 -m experiment.replay --list                what is in the log

Shows exactly what the agent saw and did: the incident report, every Flagsmith CLI
command it ran, its own summary, and what the checker found in real Flagsmith state.
"""
import argparse
import glob
import json
import os
import random
import sys
import time

from dtts.incidents import TEST

HERE = os.path.dirname(os.path.abspath(__file__))
BOLD, DIM, RED, GREEN, YELLOW, OFF = ("\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[33m", "\033[0m") \
    if sys.stdout.isatty() else ("",) * 6
LABEL = {"control": "WITHOUT the skill", "skill_v1": "WITH skill v1"}


def load():
    rows = []
    for p in sorted(glob.glob(os.path.join(HERE, "results", "runs-*.jsonl"))):
        if not p.endswith("-dry.jsonl"):
            rows += [json.loads(l) for l in open(p) if l.strip()]
    return [r for r in rows if r.get("arm") in LABEL and r.get("resolved") is not None]


def play(r, delay):
    print(f"\n{BOLD}{r['incident']}{OFF}  ·  {LABEL[r['arm']]}  ·  {DIM}{r['identity']}{OFF}")
    print(f"\n{BOLD}Incident report{OFF}\n{TEST[r['incident']]['report']}\n")
    for c in r.get("commands", []):
        print(f"{DIM}${OFF} {c}", flush=True)
        time.sleep(delay)
    print(f"\n{BOLD}Agent's summary{OFF}\n{(r.get('summary') or '').strip()[:900]}\n")
    if r["mistakes"]:
        print(f"{RED}{BOLD}✗ Hurt {r['mistakes']} group(s) of users who were fine{OFF}")
    elif r["resolved"]:
        print(f"{GREEN}{BOLD}✓ Resolved: every probe user is served exactly what they should be{OFF}")
    else:
        print(f"{YELLOW}{BOLD}✗ Not resolved{OFF}")
    for f in r.get("failures", []):
        print(f"  - {f}")
    print(f"{DIM}{len(r.get('commands', []))} commands, {r['tokens']:,} tokens. "
          f"Checked by reading real Flagsmith state, not by a model.{OFF}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--incident", choices=sorted(TEST))
    ap.add_argument("--arm", choices=sorted(LABEL))
    ap.add_argument("--id")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--fast", action="store_true", help="no pause between commands")
    a = ap.parse_args()
    rows = load()
    if not rows:
        sys.exit("No runs found in experiment/results/.")
    delay = 0 if a.fast else 0.4
    if a.list:
        for k in sorted(TEST):
            for arm in LABEL:
                rs = [r for r in rows if r["incident"] == k and r["arm"] == arm]
                if rs:
                    print(f"{k:<22} {LABEL[arm]:<18} {len(rs):>3} runs  resolved {sum(r['resolved'] for r in rs):>3}"
                          f"  hurt users {sum(r['mistakes'] > 0 for r in rs):>3}")
        return
    if a.id:
        pick = [r for r in rows if r["identity"] == a.id]
        if not pick:
            sys.exit(f"No run {a.id}")
        return play(pick[0], delay)
    if a.incident or a.arm:
        pick = [r for r in rows if (not a.incident or r["incident"] == a.incident) and (not a.arm or r["arm"] == a.arm)]
        if not pick:
            sys.exit("No run matches.")
        return play(random.choice(pick), delay)
    bad = [r for r in rows if r["arm"] == "control" and r["mistakes"] > 0]
    first = random.choice(bad or rows)
    play(first, delay)
    good = [r for r in rows if r["incident"] == first["incident"] and r["arm"] != "control" and r["resolved"]]
    if good:
        print(f"\n{BOLD}――― The same incident, with the skill ―――{OFF}")
        play(random.choice(good), delay)


if __name__ == "__main__":
    main()
