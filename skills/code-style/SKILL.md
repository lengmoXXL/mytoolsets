---
name: code-style
description: Simplify code, scripts, configuration, and documentation while preserving behavior, and simplify observable behavior in terminal and desktop products (CLI, TUI, plugin UIs). Use when asked to check code, doc, or product style, enforce minimal implementation, or review changed files, workflows, screens, commands, options, and public interfaces for simplicity, consistency, orthogonality, and unnecessary helpers, structure, control flow, comments, abstraction, redundant sections, restated content, misplaced content, scattered related code, duplicated responsibilities, unintuitive information order, unrequested documentation, workflows, states, steps, prompts, controls, compatibility paths, or legacy fallbacks.
---

# Code Style

## Goal

Simplify the implementation while preserving the observable behavior of the
version under review. Make documentation easier to read while preserving its
meaning. Simplify observable behavior in terminal and desktop products (CLI,
TUI, plugin UIs) while preserving the user's goals and public contracts. Bug
fixes change behavior, so ignore bugs you notice during the review unless they
qualify under the Bugs rule.

## Style Summary

The style is minimal and direct: every unit, state, and step serves a stated
requirement; work happens where a reader following the call flow expects it;
the same concept uses the same representation; each responsibility has one
owner; structure mirrors containment and keeps related things together;
information is ordered by dependency. Names and structure make the code
self-explanatory. Product behavior stays simple and consistent: each workflow
serves the user's goal, and each action, term, and confirmation uses one
convention.

## Review

### What to review

Use the scope the user names. For a code change, default to uncommitted changes
and inspect the exact diff; for a review of specified files or directories, read
their current contents. For product behavior, review through its screens,
workflows, and public interfaces; when the user names no scope for product
behavior, review the whole affected feature from entry to exit, including its
states and the surfaces that share its keys, terms, and confirmations. Check the
full scope at each boundary, including existing material, and inspect related
code and prose that the reviewed material calls, changes, duplicates,
contradicts, or makes outdated.

Review code from packages to files, types, functions, then implementations,
treating top-level script logic at the implementation boundary. Review
configuration from files to sections, then fields. Review documentation from
files to sections and outlines, then paragraphs and sentences. Review product
behavior from the user's goal through the workflow and its surfaces. Apply the
rules at every applicable boundary and classify a finding by the largest
boundary that must change to resolve it; changing a function signature is a
function-level finding even when its callers span several files.

When briefing a subagent, summarize only the goals and constraints the user
stated, in plain terms. Supply review context separately.

### Verify the Workflow

Identify the user's goal and follow the actions a first-time user would
naturally take. Use the product to observe what they do, see, and wait for, and
verify the result where they would look for it. Read code when needed to trace
how inputs are supplied or establish behavior you cannot observe directly.

When a test or demo prepares an input or state, trace the ordinary action and
source to the interface the feature uses. Inspect the form the feature actually
receives there, including details hidden from the user. Exercise the usual
entry with the source's output, including valid forms that differ from the
prepared sample. If direct interaction is unavailable, verify that a capture or
substitute matches what that interface delivers.

### What to report

Check all applicable boundaries and rules in one pass and report the findings
together, grouped by boundary and surface in review order. Report each issue
once under the rule that best explains the fix, and say there are no findings
only after all applicable checks pass. For product findings, tie each finding
to an observable effect and state any part of the workflow you could not
verify.

Number every finding starting at 1 and report each in this format:

```text
<number>. <location>
规则：<the violated rule under Rules>
说明：<what it violates, quoting the code, behavior, label, or message>
根因：finding <number> — <how that finding causes this problem>
```

Include the `根因：` line only when another finding causes this problem, and
omit it otherwise. Report that causing finding as its own numbered finding,
reference its number,
and explain how it causes the problem; a finding may itself be caused by
another finding, forming a chain. If several findings cause the same problem,
add one `根因：` line per causing finding.

Use `<file>:<line>` for code, configuration, and documentation findings and
`<surface>:<where>` for product findings. Keep the explanation specific to the
reviewed scope. When fixes are requested, fix the reported findings and recheck
the updated files and workflows from the largest boundary, since structural
changes can invalidate earlier judgments. Continue within the authorized scope
until all applicable checks pass or further work needs user input, then
summarize the changes, validation, and any remaining findings.

## Rules

<block name="rules.preserve-behavior">
### Preserve Behavior

Trace each proposed simplification to the affected callers. Check that the same
inputs produce the same outputs, errors, and side effects. A simplification that
requires a change to the product's behavior belongs in the product behavior
rules below.
</block>

<block name="rules.bugs">
### Bugs

Report an observable bug as a finding when it causes substantial harm to users
or can be fixed with a small, local change that preserves surrounding behavior
and shared contracts. Describe what triggers it and what happens. Mention other
bugs in non-blocking notes when the requested reporting scope permits. Limit
fixes for bugs to reportable findings.
</block>

<block name="rules.edge.fixes">
### Proportionate Edge-Case Fixes

Judge an edge case against the user's goal, the typical flow, and the
interface's promises. When a user ends a flow during its ordinary wait or the
product attempts to finish the work on a best-effort basis, treat loss of
unfinished work as minor if the last completed result is intact and the
interface made no completion promise. For a reportable bug, identify the
feedback or recovery the user needs after an unmet promise, a disrupted normal
flow, or damage to a completed result.

Mention a minor trade-off as a non-blocking note only when the user needs it to
make a choice.
</block>

### Minimal Implementation

Identify the requirement or invariant served by each unit, state, and step,
using the user's requirements, API contracts, supported callers, and
configuration as evidence.

<block name="rules.minimal-edit">
Make the smallest change that achieves the requirement: when a larger
rewrite or reorganization brings no significant gain in removing redundancy or
improving clarity, keep the minimal edit instead of restructuring working code
for marginal or cosmetic benefit, weighing each proposed diff against the
benefit it delivers.
</block>

<block name="rules.compatibility">
### Compatibility Logic

Flag fallbacks, shims, legacy paths, version and platform checks, aliases,
migrations, and tolerance for old formats that no supported caller or
configuration requires. Establish the supported scope from the user's
requirements; removing such a path changes observable behavior for the
unsupported inputs it served.
</block>

### Simple and Consistent

- **Simple.** Find the smallest workflow that serves the user's goal. Remove
  unnecessary screens, states, steps, and prompts before refining controls and
  messages.
- **Consistent.** The same action uses the same key, the same thing the same
  term, and the same kind of choice the same confirmation. Flag a second
  convention where one already serves.

<block name="rules.simple.match-approach">
#### Match the Approach to the Problem

Identify the problem, the desired outcome, and the constraints that serve it.

If a replacement satisfies an existing constraint less directly or at greater
cost, for example by adding coordination to recreate a guarantee, check
whether the goal requires that constraint. When the answer affects the
implementation, report the open question and how each answer changes the
choice, even when outputs match.
</block>

<block name="rules.simple.orthogonal">
#### Orthogonal Interfaces

Give each command, option, control, and API operation a distinct purpose. Check
that callers can make independent choices separately and combine them without
changing what either choice means. Flag actions that bundle unrelated effects
or silently override another choice. Make required dependencies and conflicts
visible.
</block>

<block name="rules.simple.verify-requirement">
#### Verify the Requirement for New Behavior

Check which stated requirement or public contract would fail if an added
workflow were removed. If the remaining flow meets them all, report one finding
that names the controls, steps, or states to remove and describes how users
would still reach the required outcome.

Check usual invocations and defaults for side effects, including effects from
test settings. Apply the Bugs rule to unintended behavior changes.
</block>

<block name="rules.simple.cues">
#### Prefer Interface Cues

Review each prompt or status label alongside the controls, selection, and
results visible in that state. A control that appears, disappears, or changes
with state can tell the user what happened and what to do next. Check what
would become unclear with the text removed. Flag repeated information and name
the visible cue that already conveys it. Add the smallest recognizable cue for
any remaining gap. Use words when the user needs a choice, consequence, or
recovery step explained.
</block>

<block name="rules.separate-paths">
### Separate Paths Require Distinct Outcomes

For each special case, trace the condition back to the entry point and follow
its result to the caller, keeping a separate path only when a supported
scenario requires a distinct outcome. Check what validation, construction, and
the object's lifetime already guarantee and flag redundant handling inside that
invariant; keep a catch, fallback, or error conversion only when it enables
recovery, fulfills an API contract, or adds useful diagnostic context, flagging
conversions that only relay the error to the same failure outcome; assess each
test against the supported behavior rather than retaining a branch just because
a test exercises it. For each finding, name the triggering state and explain
which guarantee or caller contract makes the separate path unnecessary.
</block>

<block name="rules.unrequested-docs">
### Unrequested Documentation

Flag documentation added outside the requested scope, including doc files,
README sections, usage guides, and tutorial paragraphs. Assess existing
documentation by the purpose it serves in the document.
</block>

### Directness

Put work where a reader following the owner's responsibilities and the normal
call flow would expect it to happen. When an implementation changes the expected
location or timing of an operation, or introduces a surprising side effect, make
the purpose of that choice clear where it is made, requiring a short comment
when the local code leaves the reason implicit; in the finding, state what a
reader would expect, what the code does, and which choice needs an explanation.

### Consistency

Use the same representation and conventions for the same concept across related
code or prose; flag conflicting conventions where a single convention can
satisfy the relevant contracts.

<block name="rules.consistency.request">
A user's request for a second convention is a finding when one convention
serves the need behind the request: report the conflict and the convention
that would serve it, and let the user decide.
</block>

### One Owner Per Responsibility

A responsibility has one owner, and code that repeats that responsibility calls
its owner instead of implementing the same work again (DRY); similar text alone
does not establish a shared responsibility. Flag caller-side coordination when
one owner can maintain the same invariant for all callers.

Delete a duplicate check only if the remaining code calls the owning function on
every affected path and that function validates the same input before any
operation that depends on the check.

Keep small repetitions inline when they serve separate purposes and share no
responsibility (DAMP: descriptive and meaningful phrases); flag a helper
extracted only to remove that textual similarity when it hides which value
belongs to each use.

### High Cohesion, Low Coupling

Keep each unit focused on one responsibility and related work together, and
minimize dependencies between units. Apply this from the largest boundary to the
smallest.

<block name="rules.cohesion.module">
In module design, one operation is one requirement; flag a package that serves
no requirement of its own and hides no external mechanism a test can replace. A
split is wrong when one operation's flow crosses several packages whose callers
must thread state between them, when packages only change together, or when a
package holds only types or helpers that callers must combine into a complete
operation; a merge is wrong when it joins packages with different requirements,
callers, or axes of change because they touch the same data.
</block>

<block name="rules.cohesion.file">
Code and prose belong in the file whose purpose matches their responsibility;
flag necessary content placed in a file about something else and move it to the
right file instead of duplicating it there. Judge a file's purpose by what it
actually does (its responsibility, target, and callers), not its name or
directory label; for a group of sibling files, read the group's purpose from
the members' shared responsibility or target, and flag a member that diverges
from every sibling as belonging to the file that owns its responsibility.

When a change adds a use or target, follow it to the file that serves it.
Recheck the file's containing directory against its resulting responsibility,
even when the file itself is unchanged. Keep work specific to a component with
that component. Place work that serves peer components in the same capacity in
their shared scope.
</block>

<block name="rules.cohesion.declarations">
Keep declarations read or changed together in one place, such as a helper near
its only caller or related functions in one contiguous group; flag file
organization that scatters one task across unrelated files or distant
declarations and forces the reader to jump back and forth.
</block>

<block name="rules.cohesion.type-levels">
In a class or struct, each level holds members of the same group; flag members
of different groups collapsed into one level and put each member inside the
group it belongs to.
</block>

<block name="rules.cohesion.functions">
Functions and methods expose coherent operations; flag wrappers and option
machinery that only carry a value without providing a needed abstraction, and
separate entry points that duplicate the same operation.
</block>

<block name="rules.cohesion.steps">
Keep the branches of one decision in one place and one topic's logic in one
contiguous block; use a variable immediately after modifying it, with nothing
unrelated between the change and its use.
</block>

<block name="rules.early-return">
### Control Flow Resolves Each Case Early

Handle each failure before proceeding with work that requires success; use early
returns where appropriate to keep the main path at the top indentation level.
</block>

<block name="rules.self-explanatory">
### Self-Explanatory Code Over Comments

Flag comments that restate what the code already says, such as narrating the
next line, translating a well-named identifier into prose, or labeling an
obvious block, and prefer renaming or restructuring the code so it explains
itself. A comment earns its place only when it explains the code that is
present: why a non-obvious choice in that code was made, a workaround for an
external quirk, or an invisible constraint. A comment that merely announces an
alternative the code does not take, such as a missing fallback or a rejected
approach, narrates an absence instead of explaining the present code; flag it
unless knowing about that absence is a constraint the reader needs to use the
code correctly.
</block>

### Progressive Disclosure

Present content so understanding builds gradually: each part sits where the
reader expects it and comes after what it depends on, keeping the reading
smooth and the cognitive load low. Apply this from the largest boundary to the
smallest.

<block name="rules.gradual.outline">
In a document outline, each level holds a rule whose children are cases of it,
or groups of related content; flag a case beside the rule it specializes.
</block>

<block name="rules.gradual.sections">
Content belongs under the heading whose promise matches its kind, regardless
of the section's position or whether it is the only section: a requirement or
prerequisite is not usage, and a heading that promises commands to run does not
house requirements. Move misplaced content to the right section, creating it if
needed, instead of duplicating it there.
</block>

<block name="rules.gradual.order">
Put prerequisites before the procedure and foundational concepts before the
sections that depend on them; keep one topic's sections together and flag an
outline that forces readers to jump between unrelated threads.
</block>

<block name="rules.gradual.prose">
Put what a passage depends on before the passage, such as purpose before
mechanism, a term before its first use, and an antecedent before its pronoun;
flag forward references and interleaved threads that force the reader to double
back.
</block>
