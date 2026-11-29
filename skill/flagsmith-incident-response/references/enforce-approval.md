# Enforce the approval step outside the skill

I tested putting approval into the skill's own words (v1.1: "propose, then stop").
With an on-call human present it left production untouched until a yes in 87% of runs,
against 13% for this skill (v1), but it resolved 15.7 points fewer incidents (README,
experiment 2). So this skill keeps v1's steps, and approval is enforced where the agent
cannot skip it and where it costs no accuracy: in the agent's own permission settings.

For Claude Code, add this to the project's `.claude/settings.json`. It allows only
the read-only Flagsmith commands this skill uses. Claude Code asks before any command
that isn't allowed, so every write (`flag disable`, `flag enable`, `segment create`,
and also forms a prefix rule would miss, such as `flagsmith -e Production flag
disable` or the raw `flagsmith api`) waits for your yes, whatever the skill or the
model decides. Don't add a broad rule like `Bash(flagsmith:*)` to `allow`.

```json
{
  "permissions": {
    "allow": [
      "Bash(flagsmith feature list:*)",
      "Bash(flagsmith segment list:*)",
      "Bash(flagsmith segment get:*)",
      "Bash(flagsmith flag list:*)",
      "Bash(flagsmith evaluate:*)",
      "Bash(flagsmith environment list:*)"
    ],
    "ask": [
      "Bash(flagsmith flag enable:*)",
      "Bash(flagsmith flag disable:*)",
      "Bash(flagsmith flag update:*)"
    ]
  }
}
```

The `ask` entries are a second line of defence: they keep the most common writes
behind a prompt even if someone later widens `allow`.

Other agents have an equivalent (an allowlist of commands that run without asking,
or an approval mode for shell commands): put Flagsmith's write commands outside it.

This setting is my recommendation; it was not part of the experiments, which ran the
agent through my own harness.
