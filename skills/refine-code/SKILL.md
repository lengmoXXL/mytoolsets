---
name: refine-code
description: Review code for easy-to-understand structure, consistency, and appropriate complexity.
---

# Refine Code

## Workflow

1. **Clarify** the user's goal, scope, and constraints.
2. **Inspect** the relevant code and related material it calls, changes, or duplicates.
3. **Check** the code against the rules below using a fresh, independent read-only checker subagent.
4. **Simplify** the code based on the findings and repeat the subagent check until it reports `NO FINDINGS`.

## Check

### Refine

Start with an empty review history outside the code. Repeat until the checker reports `NO FINDINGS`.

1. Give a fresh, independent read-only checker subagent the request, these rules, current code, and full review history. Ask it to check for new issues and regressions. If it raises a finding again, it must explain why the earlier decision does not resolve it.
2. Simplify the code for each accepted finding and append the finding's exact text and decision to the history. For `accept`, record what changed and why. For `denied`, explain why the finding does not apply. If one finding is partly accepted and partly denied, record both decisions for that finding. If the checker raises a denied part again, simplify it unless the checker's explanation is factually wrong, and record the new decision.
3. Recheck the updated code. After every finding has a recorded decision and every accepted part has been simplified, run one fresh whole-scope consistency check for consistent terms and representations and no contradictions or stale code. If it raises findings, simplify them and repeat from step 1 until every checker reports `NO FINDINGS`.

### Rules

#### Easy to Understand

Make names, structure, and flow explain the code directly. Keep related logic together and order code by what the reader needs to know first.

<block name="rules.helpers">
A little copying is better than a little dependency: small helpers add complexity even when they remove duplication, so inline them unless they own a substantial operation.
</block>

#### Consistency

Use one representation, term, convention, and pattern for the same concept across the codebase. Reuse existing conventions instead of adding different ones.

#### Appropriate Complexity

Use the complexity the requirement needs: avoid unnecessary code, abstraction, compatibility paths, and helpers, and do not oversimplify away required rules or behavior. Every unit and branch serves a stated requirement.

<block name="rules.match-approach">
Identify the problem, the desired outcome, and the constraints that serve it. If a replacement recreates an existing guarantee with more complexity or cost, check whether the stated goal actually requires that guarantee. Even when outputs match or tests pass, report this open question as a finding and explain how each answer changes the implementation choice.
</block>

<block name="rules.comments">
Comments are only for places the code cannot explain directly. Remove comments that restate what the code already shows.
</block>

<block name="rules.meaningful">
#### Meaningful Changes

A change must be meaningful: reject it when its problem or benefit is only guessed rather than reproducible or arguable from evidence. For example, reject a speculative fix for a bug that was never reproduced or demonstrated.
</block>

#### No Harm

<block name="rules.no-harm">
Never discard an error. If a failure is allowed, explain why in a comment; the error must still be ignored explicitly.
</block>
