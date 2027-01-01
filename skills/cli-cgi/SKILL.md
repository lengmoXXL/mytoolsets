---
name: cli-cgi
description: Write a standard CGI app around a CLI command or MCP server, with an auth subcommand when login is required. Use when asked to expose a command-line tool or MCP tools as a CGI web app, build a command-backed browser interface, or convert a terminal tool into a browser-openable app.
---

# CLI CGI

See `cli-example.py` for a CLI-backed CGI app and `mcp-example.py` for a CGI app that calls an MCP server.

## Workflow

1. **Clarify** the target data source, the views and filters it needs, which actions are read-only or destructive, and how it authenticates. Prefer a suitable CLI command when one exists; when no CLI is available, call an MCP server through its MCP interface.
2. **Inspect** the backend: use `--help` for a CLI command, or list tools and read their descriptions and input schemas for an MCP server.
3. **Build** one executable script in the target project with a shared backend layer; when the backend requires login, add an `auth` subcommand for it.
4. **Verify** CGI mode directly with CGI environment variables, test the backend calls, exercise `auth` when present, and check every view, filter, and error state.

## App structure

- One executable entry script serves standard CGI requests by default. If the backend requires login, it also handles an `auth` subcommand that runs login in a terminal; if no login is needed, do not add an `auth` subcommand.
- Keep backend execution, validation, parsing, and formatting in shared functions used by all views; do not duplicate logic or let a view bypass validation.
- The script is a CGI app that **calls** a CLI or MCP backend; it does not serve an MCP endpoint itself.
- CGI is process-per-request: do not rely on in-memory state between requests. Persist state in files or a database when needed, and keep requests independent.

## CGI contract

- Read standard CGI variables: `REQUEST_METHOD`, `QUERY_STRING`, `SCRIPT_NAME`, `PATH_INFO`, `CONTENT_TYPE`, `CONTENT_LENGTH`, and `HTTP_*` headers as needed, with sensible defaults for local testing.
- Write response headers to stdout first (`Content-Type`, optional `Status`, `Location`, `Cache-Control`), then a blank line, then the body. Encode text as UTF-8 and declare the charset in `Content-Type`.
- Support `GET`; support `POST` when the app has forms or mutations. Read exactly `CONTENT_LENGTH` bytes (bounded), validate `CONTENT_TYPE`, and return `405` for unsupported methods. Use explicit `Status: 4xx` or `Status: 5xx` responses for request or command failures; reserve non-zero exit codes for fatal script errors.
- Print only the response to stdout; write logs and diagnostics to stderr.
- Build links, form actions, and redirect targets from `SCRIPT_NAME` (or the request path) so the app works under any mount point; never hardcode scheme, host, port, or `/cgi-bin/...`.
- URL-encode query and form values, HTML-escape every attribute and text value, and preserve current query parameters in tabs, filters, back links, and refresh links.
- Use standard HTML forms (`method="get"` or `post`) for inputs and mutations, and plain anchors for navigation and filters. Make the page work without JavaScript; optional inline scripts may enhance it.
- Reference local assets with same-origin paths served by the web server, or inline CSS/JS for a self-contained page.

## Backend data and safety

### CLI backends

- Invoke the CLI directly with an argv list, never by interpolating user input into a shell command.
- Prefer non-interactive flags and structured output such as `--json`. Parse structured output and validate its shape; do not silently turn malformed results into an empty page.
- Show command failures as an error page or error panel with the useful stderr or error text.

### MCP backends

- When no suitable CLI exists, call the MCP server as a client through its MCP interface instead of writing a new wrapper around the external API. Keep MCP access behind the same shared backend layer the views call.
- Configure a real backend's server command (stdio transport) or endpoint URL (Streamable HTTP) through environment variables or a user config file, and never embed credentials in the script. A self-contained demo or example may default to a public test server command so it runs directly. Use an existing MCP client SDK when the project already has one; otherwise implement the minimal JSON-RPC client.
- Follow the MCP client flow: `initialize` with a supported `protocolVersion`, send `notifications/initialized`, discover tools with `tools/list`, and call `tools/call` with arguments validated against each tool's input schema. For stdio, speak newline-delimited JSON-RPC over the server's pipes and keep protocol traffic off CGI stdout/stderr; for Streamable HTTP, send JSON-RPC POST requests with `Accept: application/json, text/event-stream` and preserve any `Mcp-Session-Id` the server returns.
- Parse the tool result's `content` and/or `structuredContent` and validate its shape. Treat `isError: true` as a failed backend call and show its message; add timeouts and avoid retrying non-idempotent calls blindly. Never prompt interactively from an MCP tool call.
- Avoid repeated slow calls: reuse the initialized connection within one request when fetching several independent sections, fetch sections in parallel where safe, and add a short cache only when staleness is acceptable.

### Shared validation and safety

- Validate query and form parameters with fixed choices, regexes, numeric checks, and bounded lengths before calling the CLI or MCP tool.
- Keep actions read-only unless the user asked for mutations. Do not add delete, close, merge, write, or submit actions implicitly. When mutations are exposed, require `POST`, confirm intentional changes, and protect cookie-authenticated mutations against CSRF.
- Never put secrets in HTML, URLs, logs, or client-side code.

## Auth subcommand

- Add `script.py auth` only when the backend requires login. When an MCP backend is used and needs authorization, this subcommand provides its auth capability: complete the server's OAuth, device-code, browser, or token setup flow in a terminal, then store the credential in the OS keychain, the user's existing MCP client config, or a user-private file with restricted permissions (environment variables may also be supported for headless use).
- If the backend is a CLI that handles its own login, `auth` can delegate to that login command and inherit stdio.
- CGI requests never start an interactive login: they load stored credentials non-interactively and, when credentials are missing or invalid, return an actionable auth-required response telling the user to run `script.py auth`.
- `auth` must not print, echo, or persist secrets in source, query strings, HTML, or logs. Do not accept secrets over CGI requests by default.

## Interface

- Make pages self-contained, responsive, semantic, and readable in light and dark mode.
- Define local CSS variables for the default neutral theme. Light: `#ffffff` background, `#1f2328` foreground, `#f6f8fa` surface, `#e6eaef` overlay, `#d1d9e0` border, `#59636e` muted, `#0969da` accent, `#cf222e` red, `#116329` green, `#4d2d00` yellow. Dark: `#191a1b` background, `#dce3eb` foreground, `#1f2021` surface, `#20242c` overlay, `#333536` border, `#8b98a6` muted, `#3994bc` accent, `#f44747` red, `#6a9955` green, `#e5c07b` yellow. Do not depend on host-injected CSS variables.
- Let text inherit the document's default font (`font-family: inherit`) unless a font is required; use monospace only for code and fixed-width data.
- Use a plain, dense page style: plain page background, top bar with a bottom border, compact heading and metadata, 6px-radius bordered boxes and surfaces, underline tabs for filters, neutral table headers, and surface-filled buttons. Avoid gradients, heavy shadows, oversized cards, and decorative dashboard chips.
- Lead with the primary data and keep navigation, filters, and status visible. Use semantic landmarks (`<nav>`, headings, tables), label navigation groups, and mark the selected tab or filter with `aria-current="page"`.
- Use server-rendered HTML and standard navigation; optional small inline scripts must not be required for navigation.
- Keep the app script in the project it serves.

## Verification

- Run CGI mode directly with CGI environment variables (`REQUEST_METHOD`, `QUERY_STRING`, `SCRIPT_NAME`, etc.); check headers, blank line, status codes, HTML structure, links and forms, error states, and every view and filter. Test `GET` and each supported `POST` or form path.
- Test the backend directly: run the CLI commands or list and call the MCP tools the app uses, including validation errors and backend failures; verify stdout contains only the CGI response.
- When the app provides `auth`, test the login path and verify missing credentials produce an actionable auth-required error in the CGI page.
- Verify links and redirects still work when `SCRIPT_NAME` is mounted under a different path.
