---
name: attention-report
description: Find what the user cares about in noisy or large information and produce a focused, effective report. Use when asked to research, analyze, summarize, or report on a codebase, set of findings, or other material, with every item checked against the user's need.
---

# Attention Report

The user's attention is the priority. Find the information the user cares
about, process it into a logically ordered report with appropriate detail,
and remove everything that does not serve the user's request.

## 1. Clarify the need

Before researching or writing, establish what the user wants to know and what
the report should help them do:

- Goal and question: the decision, action, or understanding the report serves.
- Scope: what material to include and what to leave out.
- Output: audience, depth, length, language, filename and path.

If the request is already clear, restate the focus briefly and proceed; ask
the user only for missing information that would change the report.

## 2. Research and write

- Investigate the source material directly. Do not write from filenames,
  guesses, or assumptions.
- Keep only evidence that answers the user's question; distinguish facts from
  inferences and note meaningful uncertainty.
- Organize by the user's question, not by source order. Lead with the answer,
  then support it in a logical sequence with detail proportional to
  importance. Omit filler, repeated points, and background the user did not
  ask for.
- When reporting on code, cite every code claim with a markdown link to the
  file and line range, with the path relative to the report file:
  `[src/server.ts:42](src/server.ts#L42)` or
  `[src/server.ts:42-58](src/server.ts#L42-L58)`. Do not paste code excerpts
  or fenced code blocks. Read the file before citing it and keep line numbers
  exact; note the commit or date if the codebase is moving.
- One markdown file: one-paragraph answer first, then the sections. Write in
  the user's language and keep every line within 80 characters while writing;
  wrap prose manually instead of relying on post-formatting.
- Run the bundled `validate.py <report>` (path relative to the skill
  directory) and fix any citation problems it reports.

## 3. Verify with checker

After drafting, start an independent read-only checker (e.g. a subagent when
available). Give the checker only the user's goal, constraints, and the
draft; have it judge every item, claim, and section against one question: does
the user need this to get what they asked for?

Act on the checker's findings:

- Remove anything clearly outside the user's need, and tighten anything that
  is padded, repetitive, or disproportionate.
- If something is suspected of not being what the user wants, ask the user
  to clarify; if they do not confirm it is wanted, delete it.
- Rewrite the report, rerun `validate.py` on it and fix any citation
  problems, then verify again in the next round with a fresh checker.

Repeat round by round until the checker returns `NO FINDINGS` and every
remaining item serves the user's request. Report the final output path when
writing a file.
