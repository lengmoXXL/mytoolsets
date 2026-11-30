---
name: product-style
description: Simplify observable behavior in terminal and desktop products (CLI, TUI, plugin UIs). Use when asked to check product or UX style, or to review workflows, screens, commands, options, or public interfaces for simplicity, consistency, and orthogonality.
---

# Product Style

## Scope

Review the product's observable behavior through its screens, workflows, and
public interfaces. Look for simpler actions, choices, and results that serve
the user's goal.

Use the scope the user names. Otherwise review the whole affected feature from entry to exit, including its states and the surfaces that share its keys, terms, and confirmations.

## Verify the Workflow

Identify the user's goal and follow the actions a first-time user would naturally take. Use the product to observe what they do, see, and wait for, and verify the result where they would look for it. Read code when needed to trace how inputs are supplied or establish behavior you cannot observe directly.

When a test or demo prepares an input or state, trace the ordinary action and source to the interface the feature uses. Inspect the form the feature actually receives there, including details hidden from the user. Exercise the usual entry with the source's output, including valid forms that differ from the prepared sample. If direct interaction is unavailable, verify that a capture or substitute matches what that interface delivers.

## Bugs

Report an observable bug as a finding when it causes substantial harm to users
or can be fixed with a small, local change that preserves surrounding behavior
and shared contracts. Describe what triggers it and what happens. Mention other
bugs in non-blocking notes outside the finding format and leave them out of
style fixes.

## Proportionate Edge-Case Fixes

Use the user's goal, typical flow, and what the interface promises to judge the
impact of an edge case. If the user ends a flow during its ordinary wait, check
what the interface promised about work still in progress. Treat loss of unfinished
work as minor when the last completed result is intact and the interface made no
completion promise. Apply the same test when the implementation makes a
best-effort attempt to finish the work. When a bug warrants a finding, identify
any feedback or recovery the user needs for an unmet promise, a disrupted normal
flow, or damage to a completed result.

Mention a minor trade-off as a non-blocking note only when the user needs it to
make a choice.

## Simple and Consistent

- **Simple.** Every screen, state, step, and prompt earns its place by serving the user's goal. Flag what serves none.
- **Consistent.** The same action uses the same key, the same thing the same term, the same kind of choice the same confirmation. Flag a second convention where one already serves.

### Orthogonal Interfaces

Give each command, option, control, and API operation a distinct purpose. Check
that callers can make independent choices separately and combine them without
changing what either choice means. Flag actions that bundle unrelated effects
or silently override another choice. Make required dependencies and conflicts
visible.

### Verify the Requirement for New Behavior

Identify the user need or public contract each new behavior serves. Flag
deliberate additions that serve neither. Check usual invocations and defaults
for side effects, including effects from test settings. Apply the Bugs rule
to unintended behavior changes.

### Prefer Interface Cues

Review each prompt or status label alongside the controls, selection, and
results visible in that state. A control that appears, disappears, or changes
with state can tell the user what happened and what to do next. Check what
would become unclear with the text removed. Flag repeated information and name
the visible cue that already conveys it. Add the smallest recognizable cue for
any remaining gap. Use words when the user needs a choice, consequence, or
recovery step explained.

## Findings

Tie each finding to an observable effect. State any part of the workflow you
could not verify.

```text
<surface>:<where>
规则：<the applicable rule>
说明：<what it violates, quoting the behavior, label, or message>
```
