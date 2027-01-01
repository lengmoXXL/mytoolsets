---
name: cli-cgi
description: Turn a CLI command or tool into an executable CGI script for the WangCai preview plugin. Use when asked to expose a command-line tool as a cgi:// page, build a command-backed preview interface, or convert a terminal tool into a browser-openable view.
---

# CLI CGI

See `example.py` for a self-contained example.

## Workflow

1. **Clarify** the target CLI command, the views and filters it needs, and which actions are read-only or destructive.
2. **Inspect** the command with `--help`; prefer non-interactive flags and structured output such as `--json`.
3. **Build** one executable script in the target workspace that renders the interface and runs the CLI.
4. **Verify** it directly with CGI environment variables, then open it in the preview plugin and test every link.

## Preview contract

- Open a script with `cgi://relative/path?query` from a workspace, or open the file and click `运行CGI`.
- The script runs from the workspace root with `REQUEST_METHOD=GET`, `QUERY_STRING`, `GATEWAY_INTERFACE=CGI/1.1`, `SERVER_PROTOCOL=HTTP/1.1`, and `SCRIPT_NAME`.
- Write response headers first and a blank line after them. Support `text/html`, `text/markdown`, or `text/plain`; default to HTML when headers are absent.
- Print only the response to stdout. A non-zero exit code is shown as an execution error using stderr as its message; stderr from a zero-exit script is ignored.
- Use `<a href="cgi://...">` links for navigation, filters, and actions. Do not rely on forms, POST, `fetch`, or relative links; preview only executes `cgi://` links.
- Build link targets from `SCRIPT_NAME` (strip the leading slash) so the script works when moved or renamed. URL-encode query values and HTML-escape every attribute and text value.
- Reference local images, styles, and scripts with `file://relative/path` from the workspace. Inline CSS is usually simplest; HTML scripts execute inside the sandboxed frame.

## Command data

- Invoke the CLI directly with an argv list, never by interpolating query parameters into a shell command.
- Validate query parameters with fixed choices, regexes, or numeric checks before calling the command.
- Parse structured output and validate its shape. Do not silently turn malformed results into an empty page.
- Show command failures as an error page or error panel with the useful stderr text.
- Keep actions read-only unless the user asked for mutations. Do not add delete, close, merge, write, or submit actions implicitly.
- Avoid repeated slow calls: fetch independent sections in parallel or combine them, avoid one process per list row, and add a short cache only when staleness is acceptable.
- Preserve current query parameters in tabs, back links, and refresh links so navigation does not reset the view, filter, or selected item.

## Interface

- Make the page self-contained, responsive, and readable in light and dark mode.
- Use WangCai's built-in theme colours. In dark mode use the WangCai palette (`#191a1b` background, `#dce3eb` foreground, `#1f2021` surface, `#20242c` overlay, `#333536` border, `#8b98a6` muted, `#3994bc` accent, `#f44747` red, `#6a9955` green, `#e5c07b` yellow). In light mode use the GitHub palette bundled with WangCai (`#ffffff`, `#1f2328`, `#f6f8fa`, `#e6eaef`, `#d1d9e0`, `#59636e`, `#0969da`, `#cf222e`, `#116329`, `#4d2d00`). Define them as local CSS variables; do not assume Core `--wc-*` variables are available inside the sandboxed frame.
- Let the page inherit the preview document's default font (`font-family: inherit`) instead of hardcoding a font stack; use monospace only for code and fixed-width data.
- Follow GitHub's page style: plain page background, top bar with a bottom border, compact heading and metadata, 6px-radius bordered boxes and surfaces, underline tabs for filters, neutral table headers, and surface-filled buttons. Avoid gradients, heavy shadows, oversized cards, and decorative dashboard chips.
- Lead with the primary data and keep navigation, filters, and status visible. Use server-rendered HTML and plain anchor links; optional small inline scripts may enhance the page but must not be required for navigation.
- Keep the script in the workspace it serves. Do not add generated CGI scripts to the preview plugin repository.

## Verification

- Run the script directly with `QUERY_STRING` and `SCRIPT_NAME` set; check the CGI header, HTML structure, internal `cgi://` links, error states, and every view/filter.
- Open `cgi://...` in the preview plugin, click through the views and actions, and confirm refresh keeps the current parameters.
