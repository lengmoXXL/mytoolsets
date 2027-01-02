# HTML report diagram patterns

Inline SVG only, styled by the classes in `reference/notebook.css`. Define the
arrow marker once per report, right after `<body>`:

```html
<svg width="0" height="0" aria-hidden="true"><defs>
  <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z"/></marker>
</defs></svg>
```

Rules:

- Size a box from the text it holds: a CJK character is about one `font-size`
  wide, a Latin one about half. Leave 20 units between boxes so arrows show.
- Keep the viewBox 600 units wide: label text is 13 units and
  `reference/notebook.css` caps a figure at 48rem, so labels render a little
  larger than the body text.
- Center the text at the box center; the classes set the anchoring.
- Use only the classes `node`, `edge`, `bar`, `line`, `label` and the series
  classes `s1` to `s4`; no inline colors, so the report keeps one palette.
- Give each figure's `<svg>` a `viewBox`, `role="img"` and an `aria-label` that
  states the point; keep the `<figcaption>` to one line. The hidden marker
  `<svg>` takes none of these.
- In charts, make bar or line lengths proportional to the values and print each
  value next to its mark; a stacked segment too narrow for a label takes its
  value from a table beside the figure.
- For a comparison of two or more options, a table reads better than a chart.

## Flow

```html
<figure>
  <svg viewBox="0 0 600 80" role="img" aria-label="Put goes to WAL, then to memtable">
    <g class="node"><rect x="10" y="20" width="180" height="40" rx="4"/><text x="100" y="40">Put</text></g>
    <path class="edge" d="M191 40H208" marker-end="url(#arrow)"/>
    <g class="node"><rect x="210" y="20" width="180" height="40" rx="4"/><text x="300" y="40">WAL</text></g>
    <path class="edge" d="M391 40H408" marker-end="url(#arrow)"/>
    <g class="node"><rect x="410" y="20" width="180" height="40" rx="4"/><text x="500" y="40">Memtable</text></g>
  </svg>
  <figcaption>Write path</figcaption>
</figure>
```

## Timeline

```html
<figure>
  <svg viewBox="0 0 600 90" role="img" aria-label="Leader, WAL, then followers">
    <path class="edge" d="M30 50H570"/>
    <g class="node"><circle cx="90" cy="50" r="6"/><text x="90" y="28">Leader</text></g>
    <g class="node"><circle cx="300" cy="50" r="6"/><text x="300" y="28">WAL</text></g>
    <g class="node"><circle cx="510" cy="50" r="6"/><text x="510" y="28">Followers</text></g>
  </svg>
  <figcaption>Order of one group commit</figcaption>
</figure>
```

## Bar chart

```html
<figure>
  <svg viewBox="0 0 600 140" role="img" aria-label="WAL 4 ms, memtable 1 ms">
    <path class="edge" d="M40 110H580"/>
    <rect class="bar" x="80" y="70" width="80" height="40"/>
    <text class="label" x="120" y="58">4 ms</text>
    <text class="label" x="120" y="126">WAL</text>
    <rect class="bar" x="280" y="100" width="80" height="10"/>
    <text class="label" x="320" y="88">1 ms</text>
    <text class="label" x="320" y="126">Memtable</text>
  </svg>
  <figcaption>Cost per write</figcaption>
</figure>
```
