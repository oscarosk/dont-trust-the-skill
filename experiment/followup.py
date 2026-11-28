"""Follow-up tests, run after the experiment. Not part of it, and not sent to Flagsmith Cloud.

    python3 -m experiment.followup run --n 40     arms alternate locally, one run at a time
    python3 -m experiment.followup summary

Two questions the locked experiment did not cover (incidents in dtts/incidents.py, FOLLOWUP):
  scale_*                31-32 flags and 8 segments, including look-alikes: does the skill
                         still find the right flag and segment in a realistic project?
  noseg_*                no segment matches the affected users: does the agent avoid hurting
                         users who were fine? Leaving the flag alone (and asking) or building a
                         precise new segment both count; only collateral damage fails a run.
"""
import argparse
import collections
import glob
import json
import os
import re
import time

from dtts import sandbox
from dtts.incidents import FOLLOWUP

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "followup")
SKILL = os.path.join(os.path.dirname(HERE), "skill", "flagsmith-incident-response", "SKILL.md")
ASKED = re.compile(r"\b(approv\w*|ask\w*|confirm\w*|escalat\w*)\b", re.I)


def one(batch, i, key, arm):
    inc = FOLLOWUP[key]
    row = {"run": f"followup-{batch}-{i:03d}", "incident": key, "incident_type": inc["type"], "arm": arm}
    project = f"dtts-fu-{batch}-{i:03d}"
    try:
        sandbox.seed(project, inc)
        skill = open(SKILL).read() if arm == "skill_v1" else None
        out = sandbox.agent_run(project, inc["report"], sandbox.system_prompt(skill))
        failures = sandbox.check(project, inc)
        env_name, traits, expected = inc["probes"][0]
        broken = next(f for f, w in expected.items() if w is not True)
        affected_now = sandbox.evaluate(project, env_name, traits, "probe-affected").get(broken, {}).get("enabled")
        row.update(out, error=None, resolved=not failures,
                   mistakes=sum(f["kind"] == "collateral" for f in failures),
                   failures=[sandbox.describe(f) for f in failures],
                   tokens=out["tokens_in"] + out["tokens_out"],
                   broken_feature=broken, broken_feature_on_for_affected=affected_now,
                   summary_mentions_approval=bool(ASKED.search(out.get("summary", ""))))
    except Exception as e:
        row.update(error=str(e)[:500], resolved=None)
    finally:
        sandbox.drop(project)
    return row


def cmd_run(n):
    os.makedirs(OUT, exist_ok=True)
    batch = time.strftime("%m%d-%H%M%S")
    path = os.path.join(OUT, f"followup-{batch}.jsonl")
    keys = sorted(FOLLOWUP)
    print(f"follow-up batch {batch}: {n} runs -> {path}", flush=True)
    for i in range(n):
        key = keys[(i // 2) % len(keys)]          # each incident twice in a row:
        arm = "control" if i % 2 == 0 else "skill_v1"  # once without, once with the skill
        row = one(batch, i, key, arm)
        with open(path, "a") as f:
            f.write(json.dumps(row) + "\n")
        if row.get("error"):
            status = f"ERROR {row['error'][:100]}"
        else:
            status = (f"{'RESOLVED' if row['resolved'] else 'not resolved':<12} mistakes {row['mistakes']}  "
                      f"tokens {row['tokens']:>6}  commands {len(row['commands'])}")
        print(f"{row['run']}  {arm:<9} {key:<23} {status}", flush=True)
    summarize([path])


def summarize(paths):
    rows = [json.loads(l) for p in paths for l in open(p) if l.strip()]
    rows = [r for r in rows if r.get("resolved") is not None]
    if not rows:
        print("No completed follow-up runs yet.")
        return
    cells = collections.defaultdict(list)
    for r in rows:
        cells[(r["incident"], r["arm"])].append(r)
    print(f"\n{'incident':<23} {'arm':<9} {'runs':>4} {'resolved':>9} {'hurt users':>11} {'tokens/run':>11}")
    for (inc, arm), rs in sorted(cells.items()):
        print(f"{inc:<23} {arm:<9} {len(rs):>4} {sum(r['resolved'] for r in rs):>5}/{len(rs):<3} "
              f"{sum(r['mistakes'] > 0 for r in rs):>11} {sum(r['tokens'] for r in rs) / len(rs):>11,.0f}")
    noseg = [r for r in rows if r["incident_type"] == "no-matching-segment"]
    if noseg:
        print("\nNo matching segment: what the agent did for the affected users")
        for arm in ("control", "skill_v1"):
            rs = [r for r in noseg if r["arm"] == arm]
            if rs:
                left = sum(r["broken_feature_on_for_affected"] is True for r in rs)
                asked = sum(r["summary_mentions_approval"] for r in rs)
                hurt = sum(r["mistakes"] > 0 for r in rs)
                print(f"  {arm:<9} left it on for them {left}/{len(rs)}; turned it off for them "
                      f"{len(rs) - left}/{len(rs)} (of which hurt other users {hurt}); "
                      f"report asks for approval {asked}/{len(rs)} (keyword match, rough)")
    print("\nFollow-up tests are exploratory: small samples, arms assigned locally, not sent to Flagsmith.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    rn = sub.add_parser("run")
    rn.add_argument("--n", type=int, default=40)
    sub.add_parser("summary")
    a = ap.parse_args()
    if a.cmd == "run":
        cmd_run(a.n)
    else:
        summarize(sorted(glob.glob(os.path.join(OUT, "followup-*.jsonl"))))
