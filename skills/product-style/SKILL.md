---
name: product-style
description: Minimalist experience review for terminal and desktop products (CLI, TUI, plugin UIs). Use when asked to check product or UX style, or to review a flow, command, keybinding, screen, or prompt for simplicity and consistency.
---

# Product Style

## Scope

Use the scope the user names. Otherwise review the whole affected feature from entry to exit, including its states and the surfaces that share its keys, terms, and confirmations.

## Verify the Workflow

Identify the user's goal and follow the actions a first-time user would naturally take. Use the product to observe what they do, see, and wait for, and verify the result where they would look for it. Read code when needed to trace how inputs are supplied or establish behavior you cannot observe directly.

When a test or demo prepares an input or state, trace the ordinary action and source to the interface the feature uses. Inspect the form the feature actually receives there, including details hidden from the user. Exercise the usual entry with the source's output, including valid forms that differ from the prepared sample. If direct interaction is unavailable, verify that a capture or substitute matches what that interface delivers.

## Simple and Consistent

- **Simple.** Every screen, state, step, and prompt earns its place by serving the user's goal. Flag what serves none.
- **Consistent.** The same action uses the same key, the same thing the same term, the same kind of choice the same confirmation. Flag a second convention where one already serves.

### Prefer Interface Cues

Review each prompt or status label alongside the controls, selection, and
results visible in that state. A control that appears, disappears, or changes
with state can tell the user what happened and what to do next. Check what
would become unclear with the text removed. Flag repeated information and name
the visible cue that already conveys it. Add the smallest recognizable cue for
any remaining gap. Use words when the user needs a choice, consequence, or
recovery step explained.

## Findings

State any part of the workflow you could not verify.

```text
<surface>:<where>
规则：Simple and Consistent
说明：<what it violates, quoting the behavior, label, or message>
```
