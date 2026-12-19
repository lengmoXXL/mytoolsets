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
  sentences, full-width punctuation and a brief gloss for English terms on
  first use.
<block name="rules.headings">
- **Headings.** State what each section covers so the headings alone show
  the report's structure. Do not phrase titles or headings as questions.
</block>
- **Diagrams.** Use a diagram wherever it can carry the point. Each diagram
  stands on its own. Use prose for what the diagram cannot convey.
- **Code.** Keep code excerpts short. State the commit and link each code
  claim to the exact lines in the remote repository at that commit.
- **HTML.** Deliver one self-contained file. Copy `notebook.css` verbatim
  into `<style>` in `<head>` and `outline.js` verbatim into `<script>` just
  before `</body>`. Follow `components.md` for the outline and content
  elements and `diagrams.md` for inline SVG.

## Verify

Start with an empty review history outside the HTML.

1. Run the bundled `validate.py <report.html>` and fix any errors.
2. Give a fresh, independent read-only checker only the user's goal and
   constraints, the draft, the full history, the check rules and the output
   format. Provide access to the sources and the files referenced by the
   rules. Ask it to check for new issues and regressions.
3. Stop on `NO FINDINGS`. Otherwise revise the draft and log each finding
   verbatim with what changed and why (`accept`) or why you declined it
   (`denied`). Record both for a partial fix. Repeat from step 1.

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
