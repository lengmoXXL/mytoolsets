---
name: code-writing
description: Write or revise code for easy-to-understand structure, consistency, appropriate complexity, and evidence-based changes. Use when writing or editing code.
---

# Code Writing

## Workflow

1. **Clarify** the goal, scope, and constraints.
2. **Inspect** the code and related material.
3. **Write** or revise the code following the rules below, keeping the change focused and verified.
4. **Check** each review unit with a fresh, independent, read-only checker subagent and independent history.
5. **Revise**, rerun affected checks, and repeat the whole-scope check until all checkers report `NO FINDINGS`.

## Check

### Unit check

Use the user's scope if given; otherwise review the change and all related code, including unchanged code. Split the review into units, one feature or responsibility each, mapped to the related classes, functions, types, components, tests, and call sites. Each unit has its own fresh, independent, read-only checker subagent and independent history.

### Whole-scope check

After all unit checkers report `NO FINDINGS`, run a fresh, independent, read-only whole-scope checker with its own history, final code, unit map, and all prior findings and decisions. It checks whether those decisions are reasonable and whether the final code satisfies the request and scope under these rules. If it reports findings, restart the related unit checkers after revising, then rerun a fresh whole-scope checker until all checkers report `NO FINDINGS`.

### Revise

Record every finding and its `accept`/`deny` decision in the corresponding history using the format below. After changes, update the unit map and rerun affected unit checkers with fresh subagents and their histories until all report `NO FINDINGS`.

### Finding and history format

A finding is one line:

```text
<number>. <file>:<line> — <rule>: <issue and impact>
```

A history entry preserves the finding text and lists its decision:

```text
<finding text>
Decision:
- accept: <what changed and why>
- deny: <why it does not apply>
```

For a partial decision, include both `accept` and `deny` lines. If there are no findings, reply exactly `NO FINDINGS`.

### Rules

#### Easy to Understand

Make names, structure, and flow explain the code directly. Keep related logic together and order code by what the reader needs to know first.

<block name="rules.helpers">
A little copying is better than a little dependency. Inline small helpers unless they own a substantial operation or satisfy an interface; report any helper that only wraps a single expression, even when it removes duplication.
</block>

#### Consistency

Use one representation, term, convention, and pattern for the same concept across the codebase. Reuse existing conventions instead of adding different ones.

#### Appropriate Complexity

Use the complexity the requirement needs: avoid unnecessary code, abstraction, compatibility paths, and helpers, and do not oversimplify away required rules or behavior. Every unit and branch serves a stated requirement.

<block name="rules.match-approach">
Match the approach to the problem, desired outcome, and constraints. If a replacement recreates an existing guarantee with more complexity or cost, check whether the stated goal actually requires that guarantee. Even when outputs match or tests pass, report this open question as a finding and explain how each answer changes the implementation choice.
</block>

<block name="rules.comments">
Use comments only for what the code cannot explain. Remove comments that restate what the code already shows.
</block>

<block name="rules.no-harm">
Never discard an error. If a failure is allowed, explain why in a comment; the error must still be ignored explicitly.
</block>

#### Pragmatic

Do practical work that serves the stated goal.

<block name="rules.meaningful">
A change must be meaningful. Reject it when its problem or benefit is only guessed rather than reproducible or arguable from evidence. For example, reject a speculative fix for a bug that was never reproduced or demonstrated.
</block>
