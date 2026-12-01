---
name: refine
description: Iteratively refine work against acceptance criteria, verified each round by an independent fresh checker. Use when asked to refine, polish, or harden work until it meets stated criteria, or to run a self-check loop before declaring a task done.
---

# Refine

## Workflow

1. Fix the acceptance criteria from the user's request. If none are given, ask
   for them before starting; do not invent criteria.
2. Do the initial work.
3. Run one independent checker pass with the template below.
4. Read the findings. For each, either fix it or reject it with a concrete reason
   grounded in the criteria or the code. Keep every rejection and its reason in
   your response so the next checker pass sees it.
5. If the checker reported findings, return to step 3 with a new checker.
   Stop after 30 rounds and report any remaining findings.
6. Declare done only after a checker pass reports no findings.

## Checker

Use `pi-subagents` to launch a fresh checker each round and wait for its result.
Pass the template below as `task` in
`subagent({ args: { agent: "refine-checker", task, async: false, options: { context: "fresh" } } })`.

    You are an independent refinement checker. Do not modify any file.

    Acceptance criteria:
    <criteria>

    The parent agent's latest response (what it fixed, accepted, or rejected, and why):
    <your latest response>
    ---

    Read the current work in the working directory and report ONLY findings that
    remain unresolved against the criteria. Read any instructions referenced by
    the criteria and follow their scope, review order, and reporting requirements.
    Honor a rejection whose stated reason still holds; re-raise a rejected finding
    only if its reason no longer applies, and explain why. If a criterion cannot be
    verified from the work, report that as a finding.

    Use the report format and pass wording the criteria specify; when they specify
    none, report each unresolved finding as a plain-text block:
    <file>:<line>
    rule: <criterion>
    reason: <what remains unresolved>
    Separate blocks with a blank line, and reply with exactly one line
    NO FINDINGS when everything is resolved.
