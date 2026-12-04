---
name: product-style
description: Simplify observable behavior in terminal and desktop products (CLI, TUI, plugin UIs). Use when asked to check product or UX style, or to review workflows, screens, commands, options, or public interfaces for simplicity, consistency, orthogonality, and unneeded compatibility or legacy fallbacks.
---

# Product Style

<!-- block: scope -->
## Scope

Review the product's observable behavior through its screens, workflows, and
public interfaces. Use the scope the user names. Otherwise review the whole
affected feature from entry to exit, including its states and the surfaces that
share its keys, terms, and confirmations.

When briefing a subagent, summarize only the goals and constraints the user
stated, in plain terms. Supply review context separately.
<!-- /block -->

<!-- block: verify.workflow -->
## Verify the Workflow

Identify the user's goal and follow the actions a first-time user would naturally take. Use the product to observe what they do, see, and wait for, and verify the result where they would look for it. Read code when needed to trace how inputs are supplied or establish behavior you cannot observe directly.

When a test or demo prepares an input or state, trace the ordinary action and source to the interface the feature uses. Inspect the form the feature actually receives there, including details hidden from the user. Exercise the usual entry with the source's output, including valid forms that differ from the prepared sample. If direct interaction is unavailable, verify that a capture or substitute matches what that interface delivers.
<!-- /block -->

<!-- block: bugs -->
## Bugs

Report an observable bug as a finding when it causes substantial harm to users
or can be fixed with a small, local change that preserves surrounding behavior
and shared contracts. Describe what triggers it and what happens. Mention other
bugs in non-blocking notes when the requested reporting scope permits. Limit
fixes for bugs to reportable findings.
<!-- /block -->

<!-- block: edge.fixes -->
## Proportionate Edge-Case Fixes

Judge an edge case against the user's goal, the typical flow, and the
interface's promises. When a user ends a flow during its ordinary wait or the
product attempts to finish the work on a best-effort basis, treat loss of
unfinished work as minor if the last completed result is intact and the
interface made no completion promise. For a reportable bug, identify the
feedback or recovery the user needs after an unmet promise, a disrupted normal
flow, or damage to a completed result.

Mention a minor trade-off as a non-blocking note only when the user needs it to
make a choice.
<!-- /block -->

<!-- block: compatibility -->
## Compatibility Logic

Flag fallbacks, shims, legacy paths, version and platform checks, aliases,
migrations, and tolerance for old formats that no supported caller or
configuration requires. Establish the supported scope from the user's
requirements; removing such a path changes observable behavior for the
unsupported inputs it served.
<!-- /block -->

<!-- block: simple -->
## Simple and Consistent

- **Simple.** Find the smallest workflow that serves the user's goal. Remove
  unnecessary screens, states, steps, and prompts before refining controls and
  messages.
- **Consistent.** The same action uses the same key, the same thing the same
  term, and the same kind of choice the same confirmation. Flag a second
  convention where one already serves.

<!-- block: simple.match-approach -->
### Match the Approach to the Problem

Identify the problem, the desired outcome, and the constraints that serve it.

If a replacement satisfies an existing constraint less directly or at greater
cost, for example by adding coordination to recreate a guarantee, check
whether the goal requires that constraint. When the answer affects the
implementation, report the open question and how each answer changes the
choice, even when outputs match.
<!-- /block -->

<!-- block: simple.orthogonal -->
### Orthogonal Interfaces

Give each command, option, control, and API operation a distinct purpose. Check
that callers can make independent choices separately and combine them without
changing what either choice means. Flag actions that bundle unrelated effects
or silently override another choice. Make required dependencies and conflicts
visible.
<!-- /block -->

<!-- block: simple.verify-requirement -->
### Verify the Requirement for New Behavior

Check which stated requirement or public contract would fail if an added
workflow were removed. If the remaining flow meets them all, report one finding
that names the controls, steps, or states to remove and describes how users
would still reach the required outcome.

Check usual invocations and defaults for side effects, including effects from
test settings. Apply the Bugs rule to unintended behavior changes.
<!-- /block -->

<!-- block: simple.cues -->
### Prefer Interface Cues

Review each prompt or status label alongside the controls, selection, and
results visible in that state. A control that appears, disappears, or changes
with state can tell the user what happened and what to do next. Check what
would become unclear with the text removed. Flag repeated information and name
the visible cue that already conveys it. Add the smallest recognizable cue for
any remaining gap. Use words when the user needs a choice, consequence, or
recovery step explained.
<!-- /block -->
<!-- /block -->

<!-- block: findings -->
## Findings

Tie each finding to an observable effect. State any part of the workflow you
could not verify.

```text
<surface>:<where>
规则：<the applicable rule>
说明：<what it violates, quoting the behavior, label, or message>
```
<!-- /block -->
