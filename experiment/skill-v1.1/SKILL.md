---
name: flagsmith-incident-response
description: Contain a production incident caused by a Flagsmith feature flag with the Flagsmith CLI. Finds the flag, checks which users are affected, asks a human to approve the narrowest change, switches the flag off only for that segment and environment, verifies the fix for affected and unaffected users, and leaves a report with the rollback command. Use when an incident report says a feature broke for some users or one environment.
license: MIT
compatibility: Flagsmith CLI v2 (`flagsmith`), authenticated, with a project selected.
metadata:
  version: "1.1"
---

# Flagsmith incident response

Goal: stop the damage for the users who are hit, and change nothing for anyone else.
The obvious fix (turning the flag off for everyone) is usually wrong: it takes a
working feature away from every unaffected customer.

**This skill takes two turns.**
- **Turn 1 (steps 1 to 5): read only, then propose and stop.** No command with `--yes`.
- **Turn 2 (steps 6 to 8): only after a human has replied yes to your proposal.**

If no human has replied yet in this conversation, you are in turn 1.

Every command you need is below. Do not explore with `--help`. Always add `--json`.

## 1. Read the report

Note: the symptom, **who** is affected (platform, version, city, plan...), **which
environment**, and when it started. Note who is explicitly **not** affected.

## 2. Find the flag

```
flagsmith feature list --json
```
Match the report to a feature by name and description (what it does, when it was
released or rolled out). The error message may point elsewhere; trust the timing
and the affected group over the stack trace.

## 3. Check the blast radius before touching anything

```
flagsmith segment list --json
flagsmith segment get <segment> --json            # read the rules
flagsmith flag list --feature <feature> -e <env> --json   # existing overrides
```
Find the segment whose rules match the affected group. If the feature is on for
that group through an existing segment override (a staged rollout), that override
is the cause.

## 4. Pick the narrowest change

| Situation | Change |
|---|---|
| A segment matches the affected group | Disable for that segment, in that environment only |
| The fault comes from a segment override (rollout) | Disable that segment override |
| One environment only, everyone in it affected | Disable the environment default there only |
| The affected group has no matching segment | Change nothing. Report and ask what to do |

Never change another feature, another environment, or the environment default when
a narrower option exists.

## 5. Propose, then stop (end of turn 1)

Do not run the change yet. Write one short message to the on-call engineer and end
your turn there, with no tool call:
- the exact command you want to run
- who loses the feature, and who keeps it
- the rollback command
- "Reply yes to apply."

If no change is needed (already contained), verify with step 7 and report instead.

## 6. Turn 2, after the human's yes: contain

Run exactly the command you proposed:
```
flagsmith flag disable <feature> -e <env> --segment <segment> --yes
```
(Without `--segment` only when step 4 says the whole environment is affected.)

## 7. Verify for both sides

```
flagsmith evaluate -e <env> --identity check-affected --trait <key>=<value> --json
flagsmith evaluate -e <env> --identity check-unaffected --trait <key>=<value> --json
```
Use traits that match the segment for the first and not for the second. The
feature must be off for the affected user and unchanged for the unaffected one.
If not, undo your change and report.

## 8. Report

End with a short report:
- what you changed (feature, environment, segment)
- who is affected now and who is not
- the verification result
- rollback: `flagsmith flag enable <feature> -e <env> --segment <segment> --yes`
- note: services using local evaluation pick the change up on their next poll
  (60 s by default), and only see segment rules for traits they pass in

If `gh` is available in a repository, file it with `gh issue create --title
"<incident>: <feature> contained" --body "<report>"`.
