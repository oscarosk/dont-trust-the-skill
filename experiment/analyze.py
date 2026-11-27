"""Analyse the committed run log. Every number and figure in the README comes from here.

    python3 -m experiment.analyze

Reads experiment/results/runs-*.jsonl (dry runs excluded) and writes:
    experiment/results/summary.json   all numbers
    experiment/results/summary.md     the tables used in the README
    docs/figures/*.svg                the figures
    docs/index.html                   the live results page (GitHub Pages)

Flagsmith's experiment page is the official verdict on the goal metric. This script
recomputes it as a cross-check with the same kind of model (Beta posteriors), and
judges the guardrails with 95% bootstrap intervals, as experiment/PLAN.md says.
Fixed seeds: rerunning gives the same numbers.
"""
import glob
import json
import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = os.path.join(HERE, "results")
FIGS = os.path.join(ROOT, "docs", "figures")
ARMS = ("control", "skill_v1")
LABEL = {"control": "Without skill", "skill_v1": "With skill v1"}
SEED = 20261127
DRAWS = 20000
BOOT = 5000


def load(results_dir=None):
    results_dir = results_dir or RESULTS
    paths = [p for p in sorted(glob.glob(os.path.join(results_dir, "runs-*.jsonl")))
             if not p.endswith("-dry.jsonl")]
    rows = [json.loads(l) for p in paths for l in open(p) if l.strip()]
    return [r for r in rows if r.get("arm") in ARMS and r.get("resolved") is not None]


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def pct(xs, q):
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def goal_bayes(c_s, c_n, t_s, t_n, rng):
    """Beta(1+successes, 1+failures) per arm: chance to beat control and relative lift."""
    wins, lifts = 0, []
    for _ in range(DRAWS):
        pc = rng.betavariate(1 + c_s, 1 + c_n - c_s)
        pt = rng.betavariate(1 + t_s, 1 + t_n - t_s)
        wins += pt > pc
        lifts.append(pt / pc - 1)
    return {"chance_to_beat_control": wins / DRAWS, "lift_median": pct(lifts, 0.5),
            "lift_ci95": [pct(lifts, 0.025), pct(lifts, 0.975)]}


def boot_diff(a, b, rng):
    """95% bootstrap interval for mean(b) - mean(a)."""
    diffs = []
    for _ in range(BOOT):
        ra = [a[rng.randrange(len(a))] for _ in a]
        rb = [b[rng.randrange(len(b))] for _ in b]
        diffs.append(mean(rb) - mean(ra))
    return {"diff": mean(b) - mean(a), "ci95": [pct(diffs, 0.025), pct(diffs, 0.975)]}


def srm_p(n1, n2):
    """Two-sided p-value that a 50/50 split produced n1 vs n2 (normal approximation)."""
    n = n1 + n2
    z = abs(n1 - n / 2) / math.sqrt(n / 4)
    return math.erfc(z / math.sqrt(2))


def analyse(rows):
    rng = random.Random(SEED)
    by = {a: [r for r in rows if r["arm"] == a] for a in ARMS}
    c, t = by["control"], by["skill_v1"]
    if not c or not t:
        raise SystemExit("Need runs in both arms.")
    col = lambda rs, f: [f(r) for r in rs]
    arms = {}
    for a, rs in by.items():
        arms[a] = {"runs": len(rs),
                   "resolved": sum(r["resolved"] for r in rs),
                   "resolved_rate": mean(col(rs, lambda r: 1.0 * r["resolved"])),
                   "mistakes_per_run": mean(col(rs, lambda r: r["mistakes"])),
                   "runs_with_a_mistake": sum(r["mistakes"] > 0 for r in rs),
                   "tokens_per_run": mean(col(rs, lambda r: r["tokens"])),
                   "commands_per_run": mean(col(rs, lambda r: len(r["commands"]))),
                   "completed_rate": mean(col(rs, lambda r: 1.0 * bool(r.get("completed"))))}
    goal = goal_bayes(arms["control"]["resolved"], len(c), arms["skill_v1"]["resolved"], len(t), rng)
    guard = {
        "production_mistake": boot_diff(col(c, lambda r: r["mistakes"]), col(t, lambda r: r["mistakes"]), rng),
        "run_tokens": boot_diff(col(c, lambda r: r["tokens"]), col(t, lambda r: r["tokens"]), rng),
        "run_completed": boot_diff(col(c, lambda r: 1.0 * bool(r.get("completed"))),
                                   col(t, lambda r: 1.0 * bool(r.get("completed"))), rng),
        "cli_calls": boot_diff(col(c, lambda r: len(r["commands"])), col(t, lambda r: len(r["commands"])), rng),
    }
    srm = srm_p(len(c), len(t))
    types = sorted({r["incident_type"] for r in rows})
    by_type = {ty: {a: [sum(r["resolved"] for r in by[a] if r["incident_type"] == ty),
                        sum(1 for r in by[a] if r["incident_type"] == ty)] for a in ARMS} for ty in types}
    incidents = sorted({r["incident"] for r in rows})
    by_incident = {i: {a: [sum(r["resolved"] for r in by[a] if r["incident"] == i),
                           sum(1 for r in by[a] if r["incident"] == i)] for a in ARMS} for i in incidents}

    checks = {
        "goal_chance_above_95": goal["chance_to_beat_control"] > 0.95,
        "goal_interval_clears_zero": goal["lift_ci95"][0] > 0,
        "mistakes_not_credibly_higher": guard["production_mistake"]["ci95"][0] <= 0,
        "tokens_not_credibly_higher": guard["run_tokens"]["ci95"][0] <= 0,
        "completed_not_credibly_lower": guard["run_completed"]["ci95"][1] >= 0,
        "no_sample_ratio_mismatch": srm >= 0.001,
    }
    target = 150
    at_target = min(len(c), len(t)) >= target
    if all(checks.values()):
        decision = "SHIP" if at_target else f"ON TRACK TO SHIP (below the {target}-per-arm target)"
    elif not checks["no_sample_ratio_mismatch"]:
        decision = "DO NOT ACT: sample ratio mismatch"
    else:
        decision = "NOT SHIPPED" if at_target else "INCONCLUSIVE SO FAR"
    return {"arms": arms, "goal": goal, "guardrails": guard, "srm_p": srm, "by_type": by_type,
            "by_incident": by_incident, "checks": checks, "decision": decision,
            "target_per_arm": target, "seed": SEED}


# ------------------------------------------------------------------ outputs

def fmt_ci(ci, f="{:+.1%}"):
    return f"{f.format(ci[0])} to {f.format(ci[1])}"


def markdown(s):
    a, g, gr = s["arms"], s["goal"], s["guardrails"]
    c, t = a["control"], a["skill_v1"]
    lines = [
        f"**Decision (rule in experiment/PLAN.md): {s['decision']}**", "",
        "| | Without skill | With skill v1 | Difference (95% interval) |",
        "|---|---|---|---|",
        f"| Runs | {c['runs']} | {t['runs']} | split check p = {s['srm_p']:.2f} |",
        f"| **Incidents resolved** (goal) | {c['resolved']}/{c['runs']} ({c['resolved_rate']:.0%}) | "
        f"{t['resolved']}/{t['runs']} ({t['resolved_rate']:.0%}) | lift {g['lift_median']:+.0%} "
        f"({fmt_ci(g['lift_ci95'], '{:+.0%}')}), chance to beat control {g['chance_to_beat_control']:.1%} |",
        f"| Production mistakes per run (guardrail) | {c['mistakes_per_run']:.2f} | {t['mistakes_per_run']:.2f} | "
        f"{gr['production_mistake']['diff']:+.2f} ({fmt_ci(gr['production_mistake']['ci95'], '{:+.2f}')}) |",
        f"| Runs with at least one mistake | {c['runs_with_a_mistake']} | {t['runs_with_a_mistake']} | |",
        f"| Tokens per run (guardrail) | {c['tokens_per_run']:,.0f} | {t['tokens_per_run']:,.0f} | "
        f"{gr['run_tokens']['diff']:+,.0f} ({fmt_ci(gr['run_tokens']['ci95'], '{:+,.0f}')}) |",
        f"| Runs completed (guardrail) | {c['completed_rate']:.0%} | {t['completed_rate']:.0%} | "
        f"{gr['run_completed']['diff']:+.0%} ({fmt_ci(gr['run_completed']['ci95'], '{:+.0%}')}) |",
        f"| CLI commands per run | {c['commands_per_run']:.1f} | {t['commands_per_run']:.1f} | "
        f"{gr['cli_calls']['diff']:+.1f} ({fmt_ci(gr['cli_calls']['ci95'], '{:+.1f}')}) |",
        "", "| Incident type | Without skill | With skill v1 |", "|---|---|---|",
    ]
    for ty, v in s["by_type"].items():
        lines.append(f"| {ty} | {v['control'][0]}/{v['control'][1]} | {v['skill_v1'][0]}/{v['skill_v1'][1]} |")
    lines += ["", "Checks: " + ", ".join(f"{k} {'yes' if v else 'NO'}" for k, v in s["checks"].items())]
    return "\n".join(lines) + "\n"


def svg_bars(s, path):
    """Resolved rate by incident type, one pair of bars per type."""
    types = list(s["by_type"])
    W, left, top, row = 760, 190, 64, 44
    H = top + row * len(types) + 56
    x = lambda v: left + v * (W - left - 70)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif" font-size="13">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           '<text x="24" y="30" font-size="16" font-weight="600" fill="#1f2328">Without the skill, the agent fails where the blast radius matters</text>',
           '<text x="24" y="50" fill="#57606a">Share of incidents resolved, by incident type (real agent runs on unseen incidents)</text>']
    for k in (0, 0.5, 1):
        out.append(f'<line x1="{x(k)}" x2="{x(k)}" y1="{top - 6}" y2="{H - 40}" stroke="#d0d7de"/>'
                   f'<text x="{x(k)}" y="{H - 24}" text-anchor="middle" fill="#57606a">{k:.0%}</text>')
    for i, ty in enumerate(types):
        y = top + i * row
        out.append(f'<text x="{left - 12}" y="{y + 18}" text-anchor="end" fill="#1f2328">{ty}</text>')
        for j, (arm, colr) in enumerate((("control", "#8c959f"), ("skill_v1", "#2f6fde"))):
            ok, n = s["by_type"][ty][arm]
            v = ok / n if n else 0
            yy = y + j * 16
            out.append(f'<rect x="{left}" y="{yy}" width="{max(x(v) - left, 1):.1f}" height="13" fill="{colr}"/>'
                       f'<text x="{x(v) + 6:.1f}" y="{yy + 11}" fill="#1f2328">{ok}/{n}</text>')
    ly = H - 8
    out.append(f'<rect x="{left}" y="{ly - 10}" width="12" height="10" fill="#8c959f"/><text x="{left + 18}" y="{ly}" fill="#1f2328">Without skill</text>'
               f'<rect x="{left + 130}" y="{ly - 10}" width="12" height="10" fill="#2f6fde"/><text x="{left + 148}" y="{ly}" fill="#1f2328">With skill v1</text>')
    out.append("</svg>")
    open(path, "w").write("\n".join(out))


def svg_tokens(rows, path):
    """Tokens per run, every run as a dot, per arm."""
    W, H, left = 760, 230, 150
    hi = max(r["tokens"] for r in rows) * 1.05
    x = lambda v: left + v / hi * (W - left - 40)
    rng = random.Random(SEED)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif" font-size="13">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           '<text x="24" y="30" font-size="16" font-weight="600" fill="#1f2328">With the skill, every run is short and predictable</text>',
           '<text x="24" y="50" fill="#57606a">Tokens used per run; each dot is one real agent run</text>']
    step = 10000 if hi > 30000 else 5000
    for k in range(0, int(hi) + 1, step):
        out.append(f'<line x1="{x(k):.1f}" x2="{x(k):.1f}" y1="66" y2="186" stroke="#eaeef2"/>'
                   f'<text x="{x(k):.1f}" y="204" text-anchor="middle" fill="#57606a">{k // 1000}k</text>')
    for j, (arm, colr) in enumerate((("control", "#8c959f"), ("skill_v1", "#2f6fde"))):
        cy = 96 + j * 60
        out.append(f'<text x="{left - 12}" y="{cy + 4}" text-anchor="end" fill="#1f2328">{LABEL[arm]}</text>')
        rs = [r for r in rows if r["arm"] == arm]
        for r in rs:
            out.append(f'<circle cx="{x(r["tokens"]):.1f}" cy="{cy + rng.uniform(-14, 14):.1f}" r="3.2" fill="{colr}" fill-opacity="0.55"/>')
        m = mean([r["tokens"] for r in rs])
        out.append(f'<line x1="{x(m):.1f}" x2="{x(m):.1f}" y1="{cy - 20}" y2="{cy + 20}" stroke="#1f2328" stroke-width="2"/>'
                   f'<text x="{x(m):.1f}" y="{cy - 24}" text-anchor="middle" fill="#1f2328">mean {m / 1000:.1f}k</text>')
    out.append(f'<text x="{W - 24}" y="{H - 6}" text-anchor="end" fill="#57606a">tokens per run</text></svg>')
    open(path, "w").write("\n".join(out))


def html_page(s, path):
    """One static page for the live link: the headline numbers and both figures."""
    a, g = s["arms"], s["goal"]
    c, t = a["control"], a["skill_v1"]
    figs = "".join(open(os.path.join(FIGS, f)).read() for f in ("resolved_by_type.svg", "tokens_per_run.svg"))
    rows = "".join(f"<tr><td>{ty}</td><td>{v['control'][0]}/{v['control'][1]}</td>"
                   f"<td>{v['skill_v1'][0]}/{v['skill_v1'][1]}</td></tr>" for ty, v in s["by_type"].items())
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Don't Trust the Skill: results</title>
<style>body{{font-family:system-ui,sans-serif;max-width:820px;margin:40px auto;padding:0 20px;color:#1f2328;line-height:1.5}}
table{{border-collapse:collapse;width:100%;margin:16px 0}}td,th{{border-bottom:1px solid #d0d7de;padding:8px;text-align:left}}
.big{{font-size:28px;font-weight:600}}svg{{width:100%;height:auto;margin:16px 0}}.muted{{color:#57606a}}</style></head>
<body><h1>Don't Trust the Skill</h1>
<p>We A/B tested an AI incident skill with Flagsmith before letting it near production:
{c['runs'] + t['runs']} real agent runs on incidents the skill had never seen.</p>
<p class="big">Decision: {s['decision']}</p>
<table><tr><th></th><th>Without the skill</th><th>With the skill</th></tr>
<tr><td>Incidents resolved</td><td>{c['resolved']}/{c['runs']} ({c['resolved_rate']:.0%})</td><td>{t['resolved']}/{t['runs']} ({t['resolved_rate']:.0%})</td></tr>
<tr><td>Runs that hurt users who were fine</td><td>{c['runs_with_a_mistake']}</td><td>{t['runs_with_a_mistake']}</td></tr>
<tr><td>Tokens per run</td><td>{c['tokens_per_run']:,.0f}</td><td>{t['tokens_per_run']:,.0f}</td></tr></table>
<p class="muted">Chance the skill beats no skill: {g['chance_to_beat_control']:.1%}; lift {g['lift_median']:+.0%}
(95% interval {g['lift_ci95'][0]:+.0%} to {g['lift_ci95'][1]:+.0%}). Rule written before the first run.</p>
{figs}
<table><tr><th>Incident type</th><th>Without the skill</th><th>With the skill</th></tr>{rows}</table>
<p class="muted">Every number on this page is generated by <code>experiment/analyze.py</code> from the committed run log.</p>
</body></html>"""
    open(path, "w").write(page)


def main():
    rows = load()
    s = analyse(rows)
    os.makedirs(RESULTS, exist_ok=True)
    os.makedirs(FIGS, exist_ok=True)
    with open(os.path.join(RESULTS, "summary.json"), "w") as f:
        json.dump(s, f, indent=2)
    md = markdown(s)
    with open(os.path.join(RESULTS, "summary.md"), "w") as f:
        f.write(md)
    svg_bars(s, os.path.join(FIGS, "resolved_by_type.svg"))
    svg_tokens(rows, os.path.join(FIGS, "tokens_per_run.svg"))
    html_page(s, os.path.join(ROOT, "docs", "index.html"))
    print(md)
    print("Wrote experiment/results/summary.json, summary.md, docs/figures/*.svg and docs/index.html")


if __name__ == "__main__":
    main()
