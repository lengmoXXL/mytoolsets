---
name: code-report
description: Analyze a codebase or module and produce a markdown report that cites code with markdown file links including line numbers. Use when asked to analyze code, explain a codebase, document a module, or generate a code analysis report.
---

# Code Report

Produce a markdown report that explains code, where every claim cites the
exact code it describes.

## Scope

Confirm before writing:

- Range: whole repo, a module, or specific files.
- Audience and depth: onboarding overview vs. deep mechanism analysis.
- Output path and filename: use the user's path if given, otherwise pick
  a name that fits the report topic.

## Process

1. Map the territory first: directory layout, entry points, build/config files.
   Then read the key files. Do not write from filenames or guesses.
2. Build the dependency and call relationships that matter for the chosen scope.
   Skip anything that does not serve the report's purpose.
3. Structure for the scope: module/architecture breakdown → core flows →
   notable implementation details → risks or caveats. Drop sections
   that have nothing to say; do not pad.

## Citation rules

Reports are read in WangCai editor, where local markdown links open the
referenced file at the cited line. Follow them strictly:

- Every claim about code cites it with a markdown link whose target is the
  path relative to the report file plus a `#L` line fragment:
  `[src/server.ts:42](src/server.ts#L42)` or
  `[src/server.ts:42-58](src/server.ts#L42-L58)`.
- Do not paste code excerpts or fenced code blocks; cite code with links only.
- Use `#L<line>` for one line and `#L<start>-L<end>` for a range; a range
  link jumps to its start line.
- Read the file before citing it; line numbers must be exact at writing time.
- Citations drift when code changes — if the codebase is moving, note the
  commit or date in the report header.

## Output

- One markdown file: one-paragraph summary first, then the sections.
- Write the report in the user's language.
- Keep every line within 80 characters while writing; wrap prose manually
  instead of relying on post-formatting.
- Then run the bundled `validate.py <report>` (path relative to the skill
  directory) and fix any citation problems it reports.
- When done, report the output path.
