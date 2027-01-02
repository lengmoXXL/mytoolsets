# Content elements

An HTML report is plain semantic HTML, the way Markdown would be, and
`reference/notebook.css` styles these elements. The only report-written classes
are `outline` for the outline, `legend` for chart keys, the series classes `s1`
to `s4`, and the diagram parts in `reference/diagrams.md`; `outline.js` also
injects the `theme-toggle` button. An HTML report adds no other classes and no
inline styles. This page lists what each element looks like.

| Markdown | HTML | Looks like |
| --- | --- | --- |
| `# Title` | `<h1>` | report title, not numbered |
| `## Section` | `<h2>` | bold, numbered 1, 2, 3 |
| `### Subsection` | `<h3>` | bold, numbered 1.1, 1.2 |
| `#### Detail` | `<h4>` | bold, body size, not numbered, not in the outline |
| paragraph | `<p>` | body text |
| `- item` | `<ul><li>` | disc, then circle, then square |
| `1. item` | `<ol><li>` | decimal at every level |
| `> quote` | `<blockquote>` | grey, ruled on the left |
| table | `<table>` | ruled cells, shaded header, zebra rows |
| `code` | `<code>` | tinted monospace, two sizes below the body |
| fenced block | `<pre><code>` | the same code font in a ruled box |
| `**bold**`, `*italic*` | `<strong>`, `<em>` | bold, italic |
| `[text](url)` | `<a href>` | blue, dotted underline |
| `==marked==` | `<mark>` | highlighter |
| `---` | `<hr>` | thin rule |

## Theme

`reference/notebook.css` defines the default dark theme and a light theme
selected by `data-theme="light"` on `<html>`. `reference/outline.js` adds the
theme toggle button in the top-left corner and stores the chosen theme; HTML
reports do not write the button or the theme attribute themselves.

## Headings and the outline

Every `<h2>` and `<h3>` takes an `id`, and the outline lists them in the same
order, so its numbers match the heading numbers.

Set the outline's `aria-label` in the report's language. `outline.js` uses
it to label the divider, which readers can drag or move with the left and
right arrow keys. On wide screens the outline sits on the right; on narrow
screens it sits above the text.

```html
<nav class="outline" aria-label="Outline">
  <ol>
    <li><a href="#flow">Write path</a></li>
    <li>
      <input type="checkbox" id="o-order" checked aria-label="Fold section">
      <label for="o-order"></label><a href="#order">Order and cost</a>
      <ol><li><a href="#cost">Cost</a></li></ol>
    </li>
  </ol>
</nav>
<h2 id="flow">Write path</h2>
```

## Lists

Nest a list inside an `<li>` for a sub-list; it stays tight and takes the next
marker.

```html
<ul>
  <li>Leader collects the group
    <ul><li>Sync writers wait for the leader</li></ul>
  </li>
</ul>
```

## Figure

A diagram is inline SVG inside `<figure>`, with a one-line caption. Follow
`reference/diagrams.md` for the SVG patterns.

```html
<figure>
  <svg viewBox="0 0 600 80" role="img" aria-label="...">...</svg>
  <figcaption>The three steps of one write</figcaption>
</figure>
```

## Legend

The key for a chart with more than one series. It goes inside the `<figure>`,
between the SVG and the caption. The classes `s1` to `s4` color bars, lines and
legend swatches alike.

```html
<figure>
  <svg viewBox="0 0 600 140" role="img" aria-label="...">...</svg>
  <div class="legend"><span class="s1">WAL</span><span class="s2">Memtable</span></div>
  <figcaption>Cost per write</figcaption>
</figure>
```
