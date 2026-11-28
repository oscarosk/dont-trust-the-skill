# Enforce the approval step outside the skill

We tested putting approval into the skill's own words (v1.1: "propose, then stop").
With an on-call human present it left production untouched until a yes in 87% of runs,
against 13% for this skill (v1), but it resolved 15.7 points fewer incidents (README,
experiment 2). So this skill keeps v1's steps, and approval is enforced where the agent
cannot skip it and where it costs no accuracy: in the agent's own permission settings.

For Claude Code, add this to the project's `.claude/settings.json`. Claude Code then
asks you before it runs any Flagsmith command that writes, whatever the skill or the
model decides. Read-only commands (`feature list`, `segment get`, `evaluate`) still
run without asking.

```json
{
  "permissions": {
    "ask": [
      "Bash(flagsmith flag enable:*)",
      "Bash(flagsmith flag disable:*)",
      "Bash(flagsmith flag update:*)",
      "Bash(flagsmith segment create:*)",
      "Bash(flagsmith segment update:*)",
      "Bash(flagsmith segment delete:*)",
      "Bash(flagsmith feature create:*)",
      "Bash(flagsmith feature update:*)",
      "Bash(flagsmith feature delete:*)"
    ]
  }
}
```

Other agents have an equivalent (an allowlist of commands that run without asking,
or an approval mode for shell commands): put Flagsmith's write commands outside it.

This setting is our recommendation; it was not part of the experiments, which ran the
agent through our own harness.
