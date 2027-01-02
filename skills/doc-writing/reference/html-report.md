# HTML reports

These rules apply only to HTML reports. Markdown files and code comments keep
their native format.

## Structure and assets

- **Self-contained HTML.** Deliver one self-contained HTML file with no external
  resources. Copy `reference/notebook.css` verbatim into `<style>` in `<head>`
  and `reference/outline.js` verbatim into `<script>` just before `</body>`;
  these provide the light/dark themes and the top-left toggle button.
- **Components and diagrams.** Follow `reference/components.md` for the outline
  and content elements and `reference/diagrams.md` for inline SVG; use only the
  classes those files define and no inline styles.

## Verification

1. Run the bundled `reference/validate.py <document.html>` and fix any errors.
2. For chunked review, one review covers at most one `<h2>` section or about
   100 lines of HTML (roughly 5,000 characters of visible text). Split longer
   sections at `<h3>` or table boundaries.
3. The whole-document check includes agreement between headings and the outline.
