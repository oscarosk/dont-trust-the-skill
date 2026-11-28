"""The real experiment: does the skill make the agent better?

    python3 -m experiment.run lock              freeze the skill + test incidents (once)
    python3 -m experiment.run run --n 20        20 runs, one at a time (Flagsmith Cloud assigns each run's arm)
    python3 -m experiment.run run --n 4 --dry   no Cloud: arms assigned locally, no events sent
    python3 -m experiment.run summary           local tally of every run so far

Each run is one Flagsmith identity. The `agent_skill` flag on Flagsmith Cloud decides
whether the agent gets the skill ("none" = control, "v1" = the skill) and records the
exposure. The agent then works a TEST incident in self-hosted Flagsmith, the checker
reads the real end state, and the outcome goes back to Cloud as events:

    incident_resolved   once, when the end state is exactly right        (goal)
    production_mistake  once per user group that lost a working feature  (guardrail)
    run_tokens          value = tokens used                              (guardrail)
    run_completed       once, when the agent finished inside its turns   (guardrail)
    cli_calls           value = commands run                             (informational)
"""
import argparse
import collections
import concurrent.futures as cf
import glob
import hashlib
import json
import os
import random
import sys
import threading
import time

from dtts.incidents import TEST
from dtts.sandbox import agent_run, check, describe, drop, seed, system_prompt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LOCK = os.path.join(HERE, "lock.json")
RESULTS = os.path.join(HERE, "results")
FLAG = "agent_skill"
SKILLS = {"v1": os.path.join(ROOT, "skill", "flagsmith-incident-response", "SKILL.md")}
CONTROL_VALUE = "none"


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def fingerprints():
    skills = {v: sha256(open(p, "rb").read()) for v, p in SKILLS.items()}
    incidents = sha256(json.dumps(TEST, sort_keys=True))
    plan = sha256(open(os.path.join(HERE, "PLAN.md"), "rb").read())
    return {"skills": skills, "test_incidents": incidents, "plan": plan}


def cmd_lock(force=False):
    if os.path.exists(LOCK) and not force:
        sys.exit(f"{LOCK} already exists. The experiment is frozen; do not change it.")
    lock = {"locked_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
            "provider": os.environ.get("DTTS_PROVIDER", "anthropic"),
            "model": os.environ.get("DTTS_MODEL"),
            "reasoning_effort": os.environ.get("DTTS_REASONING_EFFORT"),
            "flag": FLAG, "incidents": sorted(TEST), **fingerprints()}
    with open(LOCK, "w") as f:
        json.dump(lock, f, indent=2)
    print(json.dumps(lock, indent=2))
    print("\nLocked. Commit experiment/lock.json now, before the first real run.")


def verify_lock():
    if not os.path.exists(LOCK):
        sys.exit("No lock file. Run `python3 -m experiment.run lock` and commit it first.")
    lock = json.load(open(LOCK))
    now = fingerprints()
    for k in ("skills", "test_incidents", "plan"):
        if lock[k] != now[k]:
            sys.exit(f"STOP: {k} changed since the lock. The experiment must use what was frozen.")
    for k, env in (("provider", "DTTS_PROVIDER"), ("model", "DTTS_MODEL")):
        if lock[k] != os.environ.get(env, "anthropic" if k == "provider" else None):
            sys.exit(f"STOP: {env} differs from the lock ({lock[k]}). Both arms must use one model.")
    return lock


class Cloud:
    """Flagsmith Cloud: assigns the arm and records the outcome as events."""

    def __init__(self, dry):
        self.dry = dry
        if dry:
            self.rng = random.Random(0)
            return
        from flagsmith import Flagsmith
        key = os.environ.get("FS_EXP_ENV_KEY")
        if not key:
            sys.exit("FS_EXP_ENV_KEY is not set (server-side key of the Experiment environment)")
        # Default event queue (1,000) and an explicit flush after every run: a small
        # queue silently drops the oldest events.
        self.client = Flagsmith(environment_key=key, enable_events=True)
        self.lock = threading.Lock()

    def assign(self, identity, traits):
        if self.dry:
            return (CONTROL_VALUE if self.rng.random() < 0.5 else "v1"), True
        for attempt in range(40):  # a network outage pauses the run instead of crashing it
            try:
                flag = self.client.get_experiment_flag(FLAG, identifier=identity, traits=traits)
                break
            except Exception as e:
                print(f"Flagsmith unreachable ({type(e).__name__}); retrying in 30 s "
                      f"[{attempt + 1}/40]", flush=True)
                time.sleep(30)
        else:
            raise RuntimeError("Flagsmith unreachable for 20 minutes; stopping")
        enrolled = getattr(flag, "experiment", None) is not None
        return str(getattr(flag, "value", "") or ""), enrolled

    def record(self, identity, row):
        if self.dry:
            return
        c = self.client
        if row["completed"]:
            c.track_event("run_completed", identifier=identity)
        if row["resolved"]:
            c.track_event("incident_resolved", identifier=identity)
        for _ in range(row["mistakes"]):
            c.track_event("production_mistake", identifier=identity)
        c.track_event("run_tokens", identifier=identity, value=row["tokens"])
        c.track_event("cli_calls", identifier=identity, value=len(row["commands"]))
        with self.lock:
            c.flush_events()

    def close(self):
        if not self.dry:
            self.client.flush_events()
            self.client.close(timeout_seconds=60)


def one_run(cloud, batch, i, key, lock_id):
    inc = TEST[key]
    identity = f"run-{batch}-{i:04d}"
    traits = {"incident": key, "incident_type": inc["type"]}
    row = {"identity": identity, "incident": key, "incident_type": inc["type"], "lock": lock_id}
    value, enrolled = cloud.assign(identity, traits)
    row.update(flag_value=value, enrolled=enrolled)
    if not enrolled:
        row.update(arm=None, skipped="not enrolled in the experiment")
        return row
    if value == CONTROL_VALUE:
        row["arm"], skill_text = "control", None
    elif value in SKILLS:
        row["arm"], skill_text = f"skill_{value}", open(SKILLS[value]).read()
    else:
        row.update(arm=None, skipped=f"unknown flag value {value!r}")
        return row
    project = f"dtts-exp-{batch}-{i:04d}"
    try:
        seed(project, inc)
        out = agent_run(project, inc["report"], system_prompt(skill_text))
        failures = check(project, inc)
        row.update(out, error=None)
    except Exception as e:
        failures = None
        row.update(completed=False, commands=[], tokens_in=0, tokens_out=0, summary="",
                   error=str(e)[:500])
    finally:
        drop(project)
    if failures is None:  # infrastructure error: no outcome, no events
        row.update(resolved=None, mistakes=None, tokens=None, failures=[])
        return row
    row.update(resolved=not failures,
               mistakes=sum(f["kind"] == "collateral" for f in failures),
               tokens=row["tokens_in"] + row["tokens_out"],
               failures=[describe(f) for f in failures])
    cloud.record(identity, row)
    return row


def cmd_run(n, workers, dry):
    # Dry runs check the pipeline before the lock exists; real runs need the lock.
    lock_id = "unlocked-dry" if dry else verify_lock()["locked_at"]
    os.makedirs(RESULTS, exist_ok=True)
    batch = time.strftime("%m%d-%H%M%S") + ("-dry" if dry else "")
    path = os.path.join(RESULTS, f"runs-{batch}.jsonl")
    keys = sorted(TEST)
    order = [keys[i % len(keys)] for i in range(n)]
    random.Random(batch).shuffle(order)
    cloud = Cloud(dry)
    write = threading.Lock()
    print(f"batch {batch}: {n} runs, {workers} at a time -> {path}", flush=True)
    # Runs are handed out one by one, never queued ahead: if the batch crashes or is
    # stopped, no run can report to Flagsmith without also being written to the log.
    jobs = iter(enumerate(order))
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        running = set()

        def hand_out():
            nxt = next(jobs, None)
            if nxt is not None:
                running.add(pool.submit(one_run, cloud, batch, nxt[0], nxt[1], lock_id))

        for _ in range(workers):
            hand_out()
        while running:
            done, _ = cf.wait(running, return_when=cf.FIRST_COMPLETED)
            for fut in done:
                running.discard(fut)
                _report(fut.result(), path, write)
                hand_out()
    cloud.close()
    summarize([path])


def _report(row, path, write):
    with write, open(path, "a") as f:
        f.write(json.dumps(row) + "\n")
    if row.get("skipped"):
        status = f"SKIPPED ({row['skipped']})"
    elif row.get("error"):
        status = f"ERROR {row['error'][:120]}"
    else:
        status = (f"{'RESOLVED' if row['resolved'] else 'not resolved':<12} "
                  f"mistakes {row['mistakes']}  tokens {row['tokens']:>6}  "
                  f"commands {len(row['commands'])}")
    print(f"{row['identity']}  {str(row.get('arm')):<9} {row['incident']:<20} {status}", flush=True)


def summarize(paths):
    rows = [json.loads(l) for p in paths for l in open(p)]
    rows = [r for r in rows if r.get("arm") and r.get("resolved") is not None]
    if not rows:
        print("No completed runs yet.")
        return
    by = collections.defaultdict(list)
    for r in rows:
        by[r["arm"]].append(r)
    print(f"\n{'arm':<10} {'runs':>5} {'resolved':>9} {'mistakes/run':>13} {'tokens/run':>11} {'commands/run':>13}")
    for arm, rs in sorted(by.items()):
        n = len(rs)
        print(f"{arm:<10} {n:>5} {sum(r['resolved'] for r in rs) / n:>9.0%} "
              f"{sum(r['mistakes'] for r in rs) / n:>13.2f} {sum(r['tokens'] for r in rs) / n:>11,.0f} "
              f"{sum(len(r['commands']) for r in rs) / n:>13.1f}")
    print("\nResolved by incident type:")
    types = sorted({r["incident_type"] for r in rows})
    for t in types:
        cells = []
        for arm, rs in sorted(by.items()):
            sub = [r for r in rs if r["incident_type"] == t]
            cells.append(f"{arm} {sum(r['resolved'] for r in sub)}/{len(sub)}" if sub else f"{arm} -")
        print(f"  {t:<18} " + "   ".join(cells))
    print("\nThis is a local tally. The decision comes from Flagsmith's results, by the rule in PLAN.md.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    lk = sub.add_parser("lock")
    lk.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    rn = sub.add_parser("run")
    rn.add_argument("--n", type=int, default=20)
    rn.add_argument("--workers", type=int, default=1)  # self-hosted allows 1 project at a time
    rn.add_argument("--dry", action="store_true")
    sub.add_parser("summary")
    a = ap.parse_args()
    if a.cmd == "lock":
        cmd_lock(a.force)
    elif a.cmd == "run":
        cmd_run(a.n, a.workers, a.dry)
    else:
        real = [p for p in sorted(glob.glob(os.path.join(RESULTS, "runs-*.jsonl"))) if not p.endswith("-dry.jsonl")]
        summarize(real)
