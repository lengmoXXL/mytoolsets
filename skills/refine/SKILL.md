---
name: refine
description: Iteratively refine work, verified each round by an independent fresh checker. Use when asked to refine, polish, or harden work until it meets stated requirements, or to run a self-check loop before declaring a task done.
---

# Refine

Follow the invocation's instructions and referenced skills for the review
criteria, scope, order and report format. If no criteria are given, check
whether the work fulfills the user's request.

Start each task with an empty review history separate from the deliverable.
Fix the work, then repeat these steps until the checker reports `NO FINDINGS`.

1. Give a fresh, independent read-only checker the request, review instructions,
   current work and full review history. Ask it to check for new issues and
   regressions against the criteria. If it raises a finding again, it should
   explain why the issue still applies given the earlier decision.
2. Address each finding and append its exact text and your decision to the
   history. For `accept`, record what changed and why. For `denied`, explain
   why you declined the change. Record both for a partial fix.
