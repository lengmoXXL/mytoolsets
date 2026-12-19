---
name: attention-report
description: Find what the user cares about in noisy or large information and produce a focused, effective HTML report that uses a diagram wherever a diagram can carry the point. Use when asked to research, analyze, summarize, or report on a codebase, set of findings, or other material, with every item checked against the user's need.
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
- Output: audience, depth, language, and the HTML file's path.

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
- Show, do not tell: carry each point with a diagram whenever a diagram can
  hold it (flow, sequence, state, timeline, comparison table, bar or line
  chart), and keep prose to what a diagram cannot show. A diagram must be
  readable on its own; follow `diagrams.md` for the inline SVG patterns.
- Write the prose as plain semantic HTML, the way you would write Markdown:
  headings, paragraphs, bullet and numbered lists, blockquotes, tables, inline
  code. The template styles these elements; `components.md` lists them. Do not
  add inline styles or invent classes.
- When the report is in Chinese, phrase it the way Chinese technical writing
  reads: short active sentences, no translated-English word order or passive
  voice; English terms stay in English with a short gloss on first use;
  full-width punctuation.
- When reporting on code, cite every code claim with a link to the file and
  line range in the remote repository (GitHub or wherever the code lives),
  pinned to the commit you read:
  `<a href="https://github.com/owner/repo/blob/COMMIT/src/server.ts#L42-L58">src/server.ts:42-58</a>`.
  Never link to local files. Read the file before citing it and keep the line
  numbers exact; state the commit in the report.
- Keep a code block short and only where the code itself is the point, such as
  a command or a few lines; the template sets it in monospace two sizes below
  the body text.
- One self-contained HTML file: the answer first, then the sections, in a
  complete document that uses `<h1>`, `<h2>`, `<figure>`, `<figcaption>` and
  `<table>` where they fit, inline SVG for diagrams, and the bundled
  `notebook.css` copied verbatim into `<style>`. Give every `<h2>` and `<h3>`
  an `id` and list them in a `<nav class="outline">` at the top of `<body>`,
  so the reader can jump between sections. A section with subsections takes a
  fold toggle before its link: a checked `<input type="checkbox" id="o-...">`
  with an `aria-label` naming the action, followed by
  `<label for="o-..."></label>`. The template numbers the headings
  and the outline by itself; do not write numbers into the heading text. No
  external stylesheets, scripts, fonts or images. Write in the user's language.
- Run the bundled `validate.py <report.html>` (path relative to the skill
  directory) and fix what it reports.

## 3. Verify with checker

After drafting, start an independent read-only checker (e.g. a subagent when
available). Give the checker only the user's goal, constraints, and the
draft; have it judge every item, claim, diagram, and section against one
question: does the user need this to get what they asked for?

Act on the checker's findings:

- Remove anything clearly outside the user's need, and tighten anything that
  is padded, repetitive, or disproportionate.
- Treat a diagram that needs the surrounding prose to be understood, or prose
  that repeats a diagram, as a finding.
- If something is suspected of not being what the user wants, ask the user to
  clarify; if they do not confirm it is wanted, delete it.
- Rewrite the report, rerun `validate.py` on it and fix what it reports, then
  verify again in the next round with a fresh checker.

Repeat round by round until the checker returns `NO FINDINGS` and every
remaining item serves the user's request. Report the final output path when
writing a file.
