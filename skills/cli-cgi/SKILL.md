---
name: cli-cgi
description: Write a standard CGI app around a CLI command or MCP server, with an auth subcommand when login is required. Use when asked to expose a command-line tool or MCP tools as a CGI web app, build a command-backed browser interface, or convert a terminal tool into a browser-openable app.
---

# CLI CGI

Examples: `cli-example.py` (CLI backend), `mcp-example.py` (MCP backend).

## Requirements

- Workflow: clarify data source, views, filters, actions, and auth; inspect the CLI `--help` or MCP schema; build one executable script with shared backend functions; verify CGI and backend behavior.
- One script serves standard CGI requests by default; add an `auth` subcommand only when login is required. Keep execution, validation, parsing, and formatting shared by all views. The app calls a CLI or MCP backend; it does not expose an MCP server itself. CGI is process-per-request, so persist state across requests instead of keeping it in memory.
- Read `REQUEST_METHOD`, `QUERY_STRING`, `SCRIPT_NAME`, `PATH_INFO`, `CONTENT_TYPE`, `CONTENT_LENGTH`, and needed `HTTP_*` variables with local-test defaults. Write headers (`Content-Type`, optional `Status`, `Location`, `Cache-Control`) to stdout, then a blank line and UTF-8 body; write logs and errors to stderr.
- Support GET; support POST when forms or mutations need it, read the bounded `CONTENT_LENGTH` body, validate `CONTENT_TYPE`, and return `405` for unsupported methods. Use explicit `Status: 4xx/5xx` for request or backend failures; reserve non-zero exit for fatal script errors.
- By default do not use workspace-relative paths. Build pages, assets, form actions, and redirects relative to the current opened file (`SCRIPT_NAME` or its directory so any mount point works); for fixed machine-root paths use `os.environ.get("CGI_GLOBAL_PREFIX", "") + "/..."` (`CGI_GLOBAL_PREFIX` is set by hosts such as WangCai preview, e.g. `/@global`; on a standard server where `/` is the URL root it is unset/empty). Never hardcode scheme, host, port, or `/cgi-bin/...`.
- URL-encode query and form values, HTML-escape attributes and text, and preserve query parameters across tabs, filters, and refresh links. Use standard forms (`get`/`post`) and plain anchors; the page must work without JavaScript.
- For actions that update only part of the page, keep the full-page link/form as the no-JS fallback, mark the enhanced control (for example `data-partial`), and add a small inline script that fetches the same CGI URL with the same GET query or POST form body plus a fragment header such as `X-CGI-Partial: 1` (`HTTP_X_CGI_PARTIAL`). The server returns only the target HTML fragment rendered by the same shared function with the same validation, statuses, and escaping; the script replaces just that container's HTML, updates the URL/state, and shows errors inside the container. Fragment responses contain no `<html>`/`<head>`, CSS, or `<script>`.
- CLI backend: invoke with an argv list and no shell interpolation; prefer non-interactive structured output (`--json`), validate its shape, and show useful stderr/error text in an error page or panel.
- MCP backend: configure server command or URL via environment variables or user config, never embed credentials; use an existing SDK or a minimal JSON-RPC client. Follow `initialize` → `notifications/initialized` → `tools/list` → `tools/call`, validate arguments and results, keep protocol traffic off CGI stdout/stderr; use newline-delimited JSON-RPC for stdio, JSON-RPC POST with `Accept: application/json, text/event-stream` and preserved `Mcp-Session-Id` for Streamable HTTP. Treat `isError: true` as failure, add timeouts, avoid blind retries of non-idempotent calls, never prompt interactively, and reuse connections or cache only when staleness is acceptable.
- Validate query/form parameters with fixed choices, regexes, numeric checks, and length limits. Keep actions read-only unless mutations were requested; mutations require POST, confirmation, and CSRF protection for cookie-authenticated changes. Never put secrets in HTML, URLs, logs, or client-side code.
- `auth` subcommand: complete login in a terminal and store credentials in the OS keychain, existing MCP config, or a restricted user file (environment variables may be supported for headless use); delegate to a CLI's own login command with stdio when applicable. CGI requests must load credentials non-interactively and return an actionable auth-required response; never print or persist secrets in source, query strings, HTML, logs, or CGI requests.
- Interface: self-contained, responsive, semantic, readable in light and dark mode with local neutral CSS variables and no dependency on host-injected CSS. Inherit the document font (monospace only for code/fixed-width data). Use a plain dense style: top bar, compact headings/metadata, 6px-radius boxes and surfaces, underline tabs, neutral table headers, surface-filled buttons; avoid gradients, heavy shadows, oversized cards, and decorative chips. Lead with primary data, keep navigation/filters/status visible, and use semantic landmarks with `aria-current="page"`. Use server-rendered HTML; optional small inline scripts may enhance actions and replace partial fragments, but full-page navigation must not require JavaScript.

## Verification

- Run directly with CGI environment variables: check headers, blank line, statuses, HTML, every view/filter/error, links and forms, both GET and POST paths, and that app links are current-file-relative while fixed machine-root links are not workspace-relative.
- Test partial updates with the fragment header: verify only the target fragment is returned (no page shell, CSS, or scripts) with correct status and escaping, and verify the no-JS link/form fallback still works as a full page.
- Test the CLI/MCP backend directly, including validation errors and failures; verify stdout contains only the CGI response.
- When `auth` exists, test the login path and missing-credentials response.
- Verify links and redirects still work when `SCRIPT_NAME` is mounted under a different path.
