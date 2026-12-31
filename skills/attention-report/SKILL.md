---
name: attention-report
description: Turn source material or an existing draft into a focused, self-contained HTML report that answers the user's question.
---

# Attention Report

## Workflow

1. **Clarify** the user's goal and constraints.
2. **Research** the relevant sources.
3. **Write** or revise the report.
4. **Check** the report against the rules below and return its path.

## Check rules

### Content

- **Simple.** Lead with the answer. Each part adds information the reader
  needs or makes the answer easier to understand.
- **Consistent.** Text, diagrams and tables agree. The same concept uses
  the same terms and visual conventions throughout.
- **Evidence.** Claims match the sources. Distinguish facts from inferences
  and make meaningful uncertainty clear.

### Report format

- **Language.** Write in the user's language. In Chinese, use short, natural
  sentences and full-width punctuation.
<block name="rules.code-terms">
- **Code terms.** When a term comes from the code, use the noun from the code
  instead of translating it. Keep the code's word in prose, headings, tables and
  diagrams; do not replace it with a Chinese translation or add a translated
  gloss.
</block>
<block name="rules.headings">
- **Headings.** State what each section covers so the headings alone show
  the report's structure. Do not phrase titles or headings as questions.
</block>
<block name="rules.prose">
- **Written prose.** Use formal written prose and name the subject directly.
  Do not address the reader or narrate the reading order ("先看…", "接下来…"),
  and avoid colloquial or metaphorical labels in prose, headings and tables
  ("典型内容", "第一站").
</block>
<block name="rules.structured">
- **Structured.** Use structured description rather than free-form prose:
  identify the subject's structure first: what it consists of, how its parts
  relate, and how a part may contain subparts. Then present details in a
  consistent order, using lists, tables, or diagrams where they clarify the
  structure. Open each section with this structure before concrete details; if a
  later paragraph introduces structure needed to understand earlier details,
  move it earlier or move those details after it. When a diagram, tree, table,
  or example presents the structure, introduce it in prose first: state what it
  shows and how its parts are grouped, and make the following text refer back
  to and explain those parts and their rules.
</block>
<block name="rules.detail">
- **Detail and emphasis.** Spend detail on what matters to the question:
  explain the main points and their structure, keep secondary or unrelated
  material brief, and omit repetition and incidental details. Emphasize only
  when necessary: without the emphasis, the reader would miss the point that
  answers the question or misjudge which point matters most. Do not emphasize a
  statement merely because it is true, relevant, or useful; supporting facts,
  examples, and isolated clarifications do not qualify.
</block>
- **Diagrams.** Use a diagram wherever it can carry the point. Each diagram
  stands on its own. Use prose for what the diagram cannot convey.
- **Code.** Keep code excerpts short. State the commit and link each code
  claim to the exact lines in the remote repository at that commit.
- **HTML.** Deliver one self-contained file. Copy `notebook.css` verbatim
  into `<style>` in `<head>` and `outline.js` verbatim into `<script>` just
  before `</body>`; these provide the light/dark themes and the top-left
  toggle button. Follow `components.md` for the outline and content
  elements and `diagrams.md` for inline SVG.

## Verify

Start with an empty review history outside the HTML.

1. Run the bundled `validate.py <report.html>` and fix any errors.
2. Keep each checker review small: one review covers at most one `<h2>`
   section or about 100 lines of HTML (roughly 5,000 characters of visible
   text). Split longer sections at `<h3>` or table boundaries. Launch one
   fresh, independent read-only checker subagent per chunk in parallel. Give
   each checker only the user's goal and constraints, its chunk, the full
   history, the check rules and the output format, plus access to the sources
   and the files referenced by the rules. Ask it to check its chunk for new
   issues and regressions. Merge findings in document order and renumber them
   from 1.
3. If any chunk reports findings, revise the draft and log each finding
   verbatim with what changed and why (`accept`) or why you declined it
   (`denied`). Record both for a partial fix. Re-run `validate.py` and the
   affected chunks. Repeat until every chunk reports `NO FINDINGS`.
4. After all chunks are clean, give one fresh, independent read-only checker a
   focused whole-report check for cross-chunk consistency: the same term for
   the same concept, headings and outline agreement, and no contradictions
   between sections. If it reports findings, revise the draft, log each
   finding as in step 3, and re-run `validate.py`, the affected chunks and the
   cross-chunk check until all of them report `NO FINDINGS`.

### Checker output

Report each issue once under the rule that best explains it. Number
findings from 1 in document order. If none, reply exactly `NO FINDINGS`.

```text
<number>. <file>:<line>
规则：<the violated rule under Check rules>
说明：<quote the text or describe the figure and explain the violation>
根因：finding <number> — <how that finding causes this problem>
```

For a repeated finding, explain why it still applies given the earlier
decision. Include `根因：` only when another numbered finding causes this
one. Give each cause its own line.
