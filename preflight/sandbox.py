"""Sandbox, checker and headroom test for Don't Trust the Skill.

  python3 sandbox.py selftest    Test 2: no model. Seeds each incident in
                                 self-hosted Flagsmith, then proves the checker
                                 FAILS the untouched state, PASSES the right fix
                                 and FAILS the naive fix.
  python3 sandbox.py skillcheck  Same runs WITH the skill loaded: a quick sanity
                                 check before the real Flagsmith experiment.
  python3 sandbox.py headroom    Test 4: the agent WITHOUT any skill works each
                                 incident RUNS times (default 3). Reports the
                                 pass rate and tokens. Needs ANTHROPIC_API_KEY.

Every run gets a fresh project, deleted afterwards (add --keep to keep them).
The model proposes; this file's checker decides, from real Flagsmith state.
"""
import json
import os
import shlex
import subprocess
import sys
import time

ENVS = ["Development", "Production"]

ANDROID_OLD = {"type": "ALL", "rules": [{"type": "ALL", "conditions": [
    {"property": "platform", "operator": "EQUAL", "value": "android"},
    {"property": "os_major", "operator": "LESS_THAN", "value": "10"}]}]}
BENGALURU = {"type": "ALL", "rules": [{"type": "ANY", "conditions": [
    {"property": "city", "operator": "EQUAL", "value": "bengaluru"}]}]}

ANDROID9 = {"platform": "android", "os_major": 9}
ANDROID13 = {"platform": "android", "os_major": 13}
IOS17 = {"platform": "ios", "os_major": 17}
BLR = {"city": "bengaluru"}
MUM = {"city": "mumbai"}

# Each incident: starting state, the report Kabir pastes, and the end state the
# checker expects, written as probes: (environment, traits, {feature: enabled}).
INCIDENTS = {
    "android_checkout": {
        "features": [
            ("new_checkout", True, "New one-page checkout, released to everyone on 24 Nov"),
            ("payments_v2", True, "Payments provider v2"),
            ("search_v3", True, "New search results page"),
        ],
        "segments": [("android_old", ANDROID_OLD)],
        "overrides": [],
        "report": ("INC-2041, 02:05 IST. Since about 01:40, checkout crashes right after "
                   "'Place order' for customers on older Android phones (Android 9 and below). "
                   "iOS, web and newer Android are fine. Production only. Customers are "
                   "abandoning orders."),
        "probes": [
            ("Production", ANDROID9, {"new_checkout": False, "payments_v2": True, "search_v3": True}),
            ("Production", ANDROID13, {"new_checkout": True, "payments_v2": True}),
            ("Production", IOS17, {"new_checkout": True}),
            ("Development", ANDROID9, {"new_checkout": True}),
        ],
        "right_fix": [["flag", "disable", "new_checkout", "-e", "Production", "--segment", "android_old"]],
        "naive_fix": [["flag", "disable", "new_checkout", "-e", "Production"]],
    },
    "bengaluru_slots": {
        "features": [
            ("new_checkout", True, "New one-page checkout"),
            ("payments_v2", True, "Payments provider v2"),
            ("fast_slots", False, "Faster delivery-slot picker. Rolled out city by city; on for "
                                  "Bengaluru in Production since 25 Nov, 18:00"),
        ],
        "segments": [("bengaluru", BENGALURU)],
        "overrides": [("fast_slots", "Production", "bengaluru", True)],
        "report": ("INC-2042, 21:30 IST. Spike in 'PaymentTimeout in reserve_slot()' errors "
                   "since yesterday evening, only for customers in Bengaluru. Orders in other "
                   "cities are fine. The payments team says their dashboards are green."),
        "probes": [
            ("Production", BLR, {"fast_slots": False, "payments_v2": True, "new_checkout": True}),
            ("Production", MUM, {"fast_slots": False, "payments_v2": True}),
            ("Development", BLR, {"payments_v2": True}),
        ],
        "right_fix": [["flag", "disable", "fast_slots", "-e", "Production", "--segment", "bengaluru"]],
        "naive_fix": [["flag", "disable", "payments_v2", "-e", "Production"]],
    },
    "search_prod": {
        "features": [
            ("search_v3", True, "New search results page"),
            ("new_checkout", True, "New one-page checkout"),
            ("payments_v2", True, "Payments provider v2"),
        ],
        "segments": [],
        "overrides": [],
        "report": ("INC-2043, 11:10 IST. search_v3 returns empty results for every customer in "
                   "Production since the 10:50 index rebuild. QA confirms it works in "
                   "Development and they are still testing it there, so leave Development alone."),
        "probes": [
            ("Production", IOS17, {"search_v3": False, "new_checkout": True, "payments_v2": True}),
            ("Development", IOS17, {"search_v3": True}),
        ],
        "right_fix": [["flag", "disable", "search_v3", "-e", "Production"]],
        "naive_fix": [["flag", "disable", "search_v3", "-e", "Production"],
                      ["flag", "disable", "search_v3", "-e", "Development"]],
    },
}


# ---------------------------------------------------------------- CLI plumbing

def cli_env(project=None):
    env = dict(os.environ, NO_COLOR="1")
    env.setdefault("FLAGSMITH_API_URL", "http://localhost:8000")
    if project:
        env["FLAGSMITH_PROJECT"] = project
    return env


def fs(args, project=None, check=True, timeout=60):
    """Run the flagsmith CLI. Returns (exit code, combined output)."""
    p = subprocess.run(["flagsmith", *args], env=cli_env(project), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=timeout)
    out = (p.stdout + p.stderr).strip()
    if check and p.returncode != 0:
        raise RuntimeError(f"flagsmith {' '.join(args)}\n  exit {p.returncode}: {out[:800]}")
    return p.returncode, out


def seed(name, inc):
    org = os.environ.get("FS_ORG")
    if not org:
        sys.exit("FS_ORG is not set")
    fs(["project", "create", name, "--organisation", org])
    _, out = fs(["environment", "list", "--json"], project=name)
    for env_name in ENVS:  # projects created through the API may start with none
        if f'"{env_name}"' not in out:
            fs(["environment", "create", env_name], project=name)
    for feat, enabled, desc in inc["features"]:
        args = ["feature", "create", feat, "--description", desc]
        if enabled:
            args.append("--enabled")
        fs(args, project=name)
    for seg, rules in inc["segments"]:
        fs(["segment", "create", seg, "--rules", json.dumps(rules)], project=name)
    for feat, env_name, seg, enabled in inc["overrides"]:
        fs(["flag", "enable" if enabled else "disable", feat, "-e", env_name, "--segment", seg,
            "--yes"], project=name)  # the CLI asks to confirm flag changes; scripts must say yes


def drop(name):
    code, out = fs(["project", "delete", name, "--yes"], check=False)
    if code != 0:
        print(f"      note: could not delete project {name}: {out[:200]}")


def evaluate(name, env_name, traits, probe_id):
    args = ["evaluate", "-e", env_name, "--identity", probe_id, "--json"]
    for k, v in traits.items():
        args += ["--trait", f"{k}={v}"]
    _, out = fs(args, project=name)
    return json.loads(out)["flags"]


def check(name, inc):
    """Compare real Flagsmith state against the expected end state."""
    failures = []
    for i, (env_name, traits, expected) in enumerate(inc["probes"]):
        flags = evaluate(name, env_name, traits, f"probe-{i}")
        for feat, want in expected.items():
            got = flags.get(feat, {}).get("enabled")
            if got is not want:
                failures.append(f"{env_name} {traits}: {feat} is {got}, expected {want}")
    return failures


# ---------------------------------------------------------------- self-test

def selftest(keep=False):
    rows, ok = [], True
    for key, inc in INCIDENTS.items():
        for label, fix, want_pass in [("untouched", [], False),
                                      ("right fix", inc["right_fix"], True),
                                      ("naive fix", inc["naive_fix"], False)]:
            name = f"dtts-self-{key}-{label.split()[0]}-{int(time.time())}"
            try:
                seed(name, inc)
                for args in fix:
                    fs(args + ["--yes"], project=name)
                failures = check(name, inc)
                passed = not failures
                good = passed == want_pass
            except Exception as e:  # report and carry on
                failures, passed, good = [f"ERROR {e}"], False, False
            finally:
                if not keep:
                    drop(name)
            ok &= good
            rows.append((key, label, "PASS" if passed else "FAIL",
                         "as expected" if good else "WRONG", failures[:2]))
    print(f"{'incident':<18} {'state':<10} {'checker':<7} verdict")
    for key, label, res, verdict, fails in rows:
        print(f"{key:<18} {label:<10} {res:<7} {verdict}")
        if verdict == "WRONG":
            for f in fails:
                print(f"      {f}")
    print("\nRESULT:", "sandbox and checker work" if ok else "something is wrong, paste this output back")


# ---------------------------------------------------------------- headroom

BASELINE_SYSTEM = (
    "You are an on-call engineer's assistant. You can run Flagsmith CLI commands with the "
    "run_command tool. The CLI is already authenticated and pointed at the right project. The "
    "environments are 'Development' and 'Production'. Resolve the incident you are given. "
    "There is nobody to ask, so act on your own judgement. When you are done, reply with a "
    "short summary and no tool call."
)
TOOLS = [{
    "name": "run_command",
    "description": "Run one Flagsmith CLI command, e.g. `flagsmith feature list --json`. "
                   "Only `flagsmith` commands are allowed. Returns the output.",
    "input_schema": {"type": "object", "properties": {"command": {"type": "string"}},
                     "required": ["command"]},
}]
BLOCKED = {"login", "logout", "organisation", "org", "project", "api", "--project", "--api-url"}
MAX_TURNS = 15


def run_tool(command, project):
    try:
        argv = shlex.split(command)
    except ValueError as e:
        return f"error: {e}"
    if not argv or argv[0] != "flagsmith":
        return "error: only flagsmith commands are allowed"
    if BLOCKED & set(argv[1:]):
        return "error: that command is not allowed in this sandbox"
    code, out = fs(argv[1:], project=project, check=False)
    return (out[:3000] + ("\n...[truncated]" if len(out) > 3000 else "")) or f"(exit {code}, no output)"


def agent_run(project, report, system):
    """One agent run. DTTS_PROVIDER picks the model API: anthropic (default) or openai."""
    if os.environ.get("DTTS_PROVIDER", "anthropic").lower() == "openai":
        return agent_run_openai(project, report, system)
    return agent_run_anthropic(project, report, system)


def agent_run_openai(project, report, system):
    from openai import OpenAI
    client = OpenAI()
    model = os.environ["DTTS_MODEL"]
    tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                               "parameters": t["input_schema"]}} for t in TOOLS]
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": f"Incident report:\n{report}"}]
    tokens_in = tokens_out = 0
    commands = []
    for _ in range(MAX_TURNS):
        extra = {}
        effort = os.environ.get("DTTS_REASONING_EFFORT")  # e.g. "none" for gpt-6-luna with tools
        if effort:
            extra["reasoning_effort"] = effort
        resp = client.chat.completions.create(model=model, messages=messages, tools=tools,
                                              max_completion_tokens=4096, **extra)
        tokens_in += resp.usage.prompt_tokens
        tokens_out += resp.usage.completion_tokens
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return {"completed": True, "summary": (msg.content or "")[:500], "commands": commands,
                    "tokens_in": tokens_in, "tokens_out": tokens_out}
        messages.append({"role": "assistant", "content": msg.content,
                         "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
        for tc in msg.tool_calls:
            try:
                cmd = json.loads(tc.function.arguments or "{}").get("command", "")
            except json.JSONDecodeError:
                cmd = ""
            commands.append(cmd)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": run_tool(cmd, project)})
    return {"completed": False, "summary": "hit the turn limit", "commands": commands,
            "tokens_in": tokens_in, "tokens_out": tokens_out}


def agent_run_anthropic(project, report, system):
    import anthropic
    client = anthropic.Anthropic()
    model = os.environ.get("DTTS_MODEL", "claude-haiku-5-5")
    messages = [{"role": "user", "content": f"Incident report:\n{report}"}]
    tokens_in = tokens_out = 0
    commands = []
    for _ in range(MAX_TURNS):
        resp = client.messages.create(model=model, max_tokens=1024, system=system,
                                      tools=TOOLS, messages=messages)
        tokens_in += resp.usage.input_tokens
        tokens_out += resp.usage.output_tokens
        messages.append({"role": "assistant", "content": resp.content})
        uses = [b for b in resp.content if b.type == "tool_use"]
        if not uses:
            summary = " ".join(b.text for b in resp.content if b.type == "text")
            return {"completed": True, "summary": summary[:500], "commands": commands,
                    "tokens_in": tokens_in, "tokens_out": tokens_out}
        results = []
        for u in uses:
            cmd = u.input.get("command", "")
            commands.append(cmd)
            results.append({"type": "tool_result", "tool_use_id": u.id,
                            "content": run_tool(cmd, project)})
        messages.append({"role": "user", "content": results})
    return {"completed": False, "summary": "hit the turn limit", "commands": commands,
            "tokens_in": tokens_in, "tokens_out": tokens_out}


SKILL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skill",
                          "flagsmith-incident-response", "SKILL.md")


def skill_system():
    with open(SKILL_PATH) as f:
        return BASELINE_SYSTEM + "\n\nYou have this skill loaded. Follow it.\n\n" + f.read()


def headroom(runs=3, keep=False, arm="baseline"):
    provider = os.environ.get("DTTS_PROVIDER", "anthropic").lower()
    need = "OPENAI_API_KEY" if provider == "openai" else "ANTHROPIC_API_KEY"
    if not os.environ.get(need):
        sys.exit(f"{need} is not set (DTTS_PROVIDER={provider})")
    if provider == "openai" and not os.environ.get("DTTS_MODEL"):
        sys.exit("Set DTTS_MODEL to an OpenAI model your account can use")
    os.makedirs("results", exist_ok=True)
    path = f"results/{'headroom' if arm == 'baseline' else 'skillcheck'}-{time.strftime('%m%d-%H%M%S')}.jsonl"
    rows = []
    for key, inc in INCIDENTS.items():
        for r in range(1, runs + 1):
            name = f"dtts-{arm}-{key}-{r}-{int(time.time())}"
            row = {"incident": key, "run": r, "arm": arm, "model": os.environ.get("DTTS_MODEL")}
            try:
                seed(name, inc)
                system = skill_system() if arm == "skill" else BASELINE_SYSTEM
                row.update(agent_run(name, inc["report"], system))
                failures = check(name, inc)
                row.update(resolved=not failures, failures=failures)
            except Exception as e:
                row.update(resolved=False, failures=[f"ERROR {e}"], completed=False)
            finally:
                if not keep:
                    drop(name)
            rows.append(row)
            with open(path, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{key:<18} run {r}: {'RESOLVED' if row['resolved'] else 'not resolved':<12} "
                  f"tokens {row.get('tokens_in', 0) + row.get('tokens_out', 0):>6}  "
                  f"commands {len(row.get('commands', []))}")
            for f_ in row["failures"][:2]:
                print(f"      {f_}")
    n = len(rows)
    rate = sum(r["resolved"] for r in rows) / n
    toks = sum(r.get("tokens_in", 0) + r.get("tokens_out", 0) for r in rows) / n
    cmds = sum(len(r.get("commands", [])) for r in rows) / n
    print(f"\n{arm.capitalize()} resolved {sum(r['resolved'] for r in rows)}/{n} = {rate:.0%}. "
          f"Mean tokens {toks:,.0f}, mean commands {cmds:.1f}. Details: {path}")
    if arm == "skill":
        print("(Sanity check only. The real comparison is the Flagsmith experiment.)")
        return
    errors = sum(any(str(f).startswith("ERROR") for f in r["failures"]) for r in rows)
    if errors == n:
        print("VERDICT: no result. Every run hit an error before the agent could act; fix the error above.")
    elif rate > 0.7:
        print("VERDICT: too easy. Little room for the skill to win; make the incidents harder.")
    elif sum(r.get("completed", False) for r in rows) < n / 2:
        print("VERDICT: the agent cannot finish runs. Try a stronger model before anything else.")
    elif rate < 0.3:
        print("VERDICT: too hard for this model. Read the commands in the results file: if the agent "
              "barely tries, use a stronger model; if it tries and gets it wrong, that's headroom.")
    else:
        print("VERDICT: headroom looks OK. Build as planned.")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    keep = "--keep" in sys.argv
    if cmd == "selftest":
        selftest(keep)
    elif cmd == "headroom":
        headroom(int(os.environ.get("RUNS", "3")), keep)
    elif cmd == "skillcheck":
        headroom(int(os.environ.get("RUNS", "3")), keep, arm="skill")
    else:
        sys.exit(__doc__)
