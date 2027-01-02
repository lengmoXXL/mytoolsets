#!/usr/bin/env python3
"""Example standard CGI app that calls an MCP server as a client.

Defaults to `npx -y @modelcontextprotocol/server-everything` for easy testing;
override with `MCP_SERVER_COMMAND` as a JSON argv list, for example
`["python3", "server.py"]`. CGI mode lists tools on GET and calls a tool on POST.
"""
from __future__ import annotations

import html
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime
from urllib.parse import parse_qs

DEFAULT_MCP_SERVER_COMMAND = ["npx", "-y", "@modelcontextprotocol/server-everything"]
MCP_PROTOCOL_VERSION = "2025-03-26"
REQUEST_TIMEOUT = 15.0
MAX_BODY_BYTES = 65536

CSS = """
:root {
  color-scheme: light dark;
  --font-mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
  --bg: #ffffff;
  --fg: #1f2328;
  --surface: #f6f8fa;
  --overlay: #e6eaef;
  --border: #d1d9e0;
  --muted: #59636e;
  --accent: #0969da;
  --red: #cf222e;
  --green: #116329;
  --yellow: #4d2d00;
  --red-soft: color-mix(in srgb, var(--red) 12%, var(--bg));
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #191a1b;
    --fg: #dce3eb;
    --surface: #1f2021;
    --overlay: #20242c;
    --border: #333536;
    --muted: #8b98a6;
    --accent: #3994bc;
    --red: #f44747;
    --green: #6a9955;
    --yellow: #e5c07b;
  }
}
* { box-sizing: border-box; }
html { background: var(--bg); }
body {
  margin: 0;
  background: var(--bg);
  color: var(--fg);
  font-family: inherit;
  font-size: 14px;
  line-height: 1.5;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
a:focus-visible, textarea:focus-visible, button:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  border-radius: 6px;
}
code {
  font-family: var(--font-mono);
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--surface);
  font-size: 12px;
}
.wrap { max-width: 1012px; margin: 0 auto; padding: 0 16px 40px; }
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 0;
  border-bottom: 1px solid var(--border);
}
.brand { flex: none; display: flex; align-items: center; gap: 8px; font-size: 14px; font-weight: 600; }
.brand-icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 24px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
  color: var(--accent);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  line-height: 1;
}
.host {
  min-width: 0;
  padding: 2px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--muted);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin: 24px 0 16px;
}
.eyebrow { color: var(--muted); font-size: 12px; }
h1 { margin: 2px 0 4px; font-size: 20px; font-weight: 600; line-height: 1.25; overflow-wrap: anywhere; }
.subtitle { color: var(--muted); font-size: 13px; }
.refresh {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
  color: var(--fg);
  font-size: 12px;
  font-weight: 600;
  line-height: 20px;
  white-space: nowrap;
}
.refresh:hover { background: var(--overlay); text-decoration: none; }
.tool-list { display: flex; flex-direction: column; gap: 12px; }
.card {
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--bg);
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--surface);
}
.card-head h2 { min-width: 0; margin: 0; font-size: 13px; font-weight: 600; overflow-wrap: anywhere; }
.card-body.padded { padding: 14px 16px; }
.description { margin: 0 0 10px; color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
.schema {
  margin: 0 0 12px;
  padding: 10px 12px;
  overflow-x: auto;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.call-form { display: flex; flex-direction: column; gap: 6px; }
.field-label { color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
textarea {
  width: 100%;
  min-height: 64px;
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--bg);
  color: var(--fg);
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.5;
  resize: vertical;
}
.form-actions { display: flex; justify-content: flex-end; }
.button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
  color: var(--fg);
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  line-height: 20px;
  white-space: normal;
  overflow-wrap: anywhere;
  cursor: pointer;
}
.button:hover { background: var(--overlay); }
.call-result { margin-top: 12px; }
.call-result:empty { display: none; }
.result { margin-bottom: 16px; }
.call-result .result { margin-bottom: 0; }
.result-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--surface);
}
.result-head h2 { margin: 0; font-size: 13px; font-weight: 600; color: var(--muted); }
.detail-meta { color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
.output {
  margin: 0;
  padding: 12px 16px;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.empty { padding: 32px 16px; color: var(--muted); text-align: center; }
.error {
  margin-bottom: 16px;
  padding: 12px 16px;
  border: 1px solid var(--red);
  border-radius: 6px;
  background: var(--red-soft);
  color: var(--fg);
}
.error strong { display: block; }
.error-message { margin-top: 4px; white-space: pre-wrap; overflow-wrap: anywhere; }
.footer { margin-top: 20px; padding-top: 12px; border-top: 1px solid var(--border); color: var(--muted); font-size: 12px; text-align: center; }
@media (max-width: 720px) {
  .hero { flex-direction: column; }
  .result-head { align-items: flex-start; flex-direction: column; gap: 4px; }
}
""".strip()

SCRIPT = """
(() => {
  async function submitForm(form) {
    const card = form.closest('section.card');
    const target = card ? card.querySelector('.call-result') : null;
    if (!target) return;
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = true;
    target.setAttribute('aria-busy', 'true');
    try {
      const params = new URLSearchParams();
      const data = new FormData(form);
      for (const [name, value] of data) {
        if (typeof value === 'string') params.append(name, value);
      }
      const response = await fetch(form.action, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
          'X-CGI-Partial': '1',
        },
        body: params.toString(),
      });
      const type = response.headers.get('Content-Type') || '';
      const text = await response.text();
      if (!type.includes('text/html')) throw new Error(text.trim() || `HTTP ${response.status}`);
      target.innerHTML = text;
      target.scrollIntoView({ block: 'nearest' });
    } catch (error) {
      const box = document.createElement('div');
      box.className = 'error';
      box.setAttribute('role', 'alert');
      box.textContent = error instanceof Error ? error.message : '请求失败';
      target.replaceChildren(box);
    } finally {
      target.removeAttribute('aria-busy');
      if (button) button.disabled = false;
    }
  }
  document.addEventListener('submit', (event) => {
    if (event.defaultPrevented) return;
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || !form.matches('form[data-partial]')) return;
    event.preventDefault();
    void submitForm(form);
  });
})();
""".strip()


class HttpError(Exception):
    def __init__(self, message: str, status: str = "400 Bad Request", allow: str | None = None):
        super().__init__(message)
        self.status = status
        self.allow = allow


def esc(value: object) -> str:
    """Keep one escaping contract: None is empty; all text and attributes are quote-escaped."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def env_command(name: str) -> list[str] | None:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        raise RuntimeError(f"{name} 必须是 JSON 字符串数组") from None
    if not isinstance(value, list) or not value or not all(isinstance(item, str) and item for item in value):
        raise RuntimeError(f"{name} 必须是非空字符串数组")
    return value


def read_response(messages: queue.Queue, request_id: int, reader_error: list[BaseException]) -> object:
    deadline = time.monotonic() + REQUEST_TIMEOUT
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("MCP 请求超时")
        try:
            line = messages.get(timeout=remaining)
        except queue.Empty:
            raise RuntimeError("MCP 请求超时") from None
        if line is None:
            if reader_error:
                raise RuntimeError(f"读取 MCP 输出失败：{reader_error[0]}")
            raise RuntimeError("MCP 服务器已退出")
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            raise RuntimeError("MCP 服务器返回了无效 JSON") from None
        if not isinstance(message, dict) or message.get("id") != request_id:
            continue
        if "error" in message:
            error = message.get("error")
            detail = error.get("message") if isinstance(error, dict) else str(error)
            raise RuntimeError(f"MCP 错误：{detail}")
        return message.get("result")


def matches_type(value: object, expected_type: str) -> bool:
    checks = {
        "object": lambda item: isinstance(item, dict),
        "array": lambda item: isinstance(item, list),
        "string": lambda item: isinstance(item, str),
        "boolean": lambda item: isinstance(item, bool),
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
        "null": lambda item: item is None,
    }
    check = checks.get(expected_type)
    return check(value) if check is not None else True


def validate_schema(value: object, schema: object, path: str = "arguments") -> None:
    if not isinstance(schema, dict):
        return
    expected_type = schema.get("type")
    if isinstance(expected_type, str):
        expected_types = [expected_type]
    elif isinstance(expected_type, list) and expected_type and all(isinstance(item, str) for item in expected_type):
        expected_types = expected_type
    else:
        expected_types = []
    if expected_types and not any(matches_type(value, item) for item in expected_types):
        raise ValueError(f"{path} 必须为 {' 或 '.join(expected_types)}")
    for keyword in ("anyOf", "oneOf"):
        branches = schema.get(keyword)
        if not isinstance(branches, list) or not branches:
            continue
        matches = 0
        for branch in branches:
            if not isinstance(branch, dict):
                continue
            try:
                validate_schema(value, branch, path)
                matches += 1
            except ValueError:
                pass
        if keyword == "anyOf" and matches == 0:
            raise ValueError(f"{path} 不符合 anyOf 约束")
        if keyword == "oneOf" and matches != 1:
            raise ValueError(f"{path} 不符合 oneOf 约束")
    allowed_values = schema.get("enum")
    if isinstance(allowed_values, list) and value not in allowed_values:
        raise ValueError(f"{path} 必须是允许的枚举值")
    if isinstance(value, dict):
        properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        required = schema.get("required") if isinstance(schema.get("required"), list) else []
        for key in required:
            if isinstance(key, str) and key not in value:
                raise ValueError(f"缺少参数 {path}.{key}")
        for key, item in value.items():
            if key in properties:
                validate_schema(item, properties[key], f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                raise ValueError(f"不允许的参数 {path}.{key}")
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            validate_schema(item, schema["items"], f"{path}[{index}]")


def mcp_session(command: list[str], tool_name: str | None = None, arguments: dict | None = None) -> tuple[list[dict], dict | None]:
    try:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
    except OSError as error:
        raise RuntimeError(f"无法启动 MCP 服务器：{error}") from None
    messages: queue.Queue = queue.Queue()
    reader_error: list[BaseException] = []

    def reader() -> None:
        try:
            for line in proc.stdout:
                messages.put(line)
        except Exception as error:
            reader_error.append(error)
        finally:
            messages.put(None)

    threading.Thread(target=reader, daemon=True).start()
    next_id = 0

    def send(method: str, params: dict, notify: bool = False) -> int | None:
        nonlocal next_id
        message: dict[str, object] = {"jsonrpc": "2.0", "method": method, "params": params}
        if notify:
            request_id = None
        else:
            next_id += 1
            request_id = next_id
            message["id"] = request_id
        payload = json.dumps(message, ensure_ascii=False) + "\n"
        write_error: list[BaseException] = []

        def write() -> None:
            try:
                proc.stdin.write(payload)
                proc.stdin.flush()
            except Exception as error:
                write_error.append(error)

        writer = threading.Thread(target=write, daemon=True)
        writer.start()
        writer.join(REQUEST_TIMEOUT)
        if writer.is_alive():
            raise RuntimeError("MCP 请求超时")
        if write_error:
            raise RuntimeError(f"MCP 连接已断开：{write_error[0]}")
        return request_id

    try:
        init_id = send("initialize", {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "cli-cgi-mcp-example", "version": "1.0.0"},
        })
        init = read_response(messages, init_id, reader_error)
        if not isinstance(init, dict):
            raise RuntimeError("MCP initialize 返回格式无效")
        if init.get("protocolVersion") != MCP_PROTOCOL_VERSION:
            raise RuntimeError("MCP initialize 返回了不支持的 protocolVersion")
        if not isinstance(init.get("capabilities"), dict):
            raise RuntimeError("MCP initialize 返回的 capabilities 格式无效")
        server_info = init.get("serverInfo")
        if not (
            isinstance(server_info, dict)
            and isinstance(server_info.get("name"), str)
            and server_info["name"]
            and isinstance(server_info.get("version"), str)
            and server_info["version"]
        ):
            raise RuntimeError("MCP initialize 返回的 serverInfo 格式无效")
        send("notifications/initialized", {}, notify=True)
        list_id = send("tools/list", {})
        tools_result = read_response(messages, list_id, reader_error)
        if not isinstance(tools_result, dict) or not isinstance(tools_result.get("tools"), list):
            raise RuntimeError("MCP tools/list 返回格式无效")
        tools = tools_result["tools"]
        if not all(
            isinstance(tool, dict)
            and isinstance(tool.get("name"), str)
            and tool["name"]
            and isinstance(tool.get("inputSchema"), dict)
            for tool in tools
        ):
            raise RuntimeError("MCP tools/list 返回了无效工具")
        call_result = None
        if tool_name is not None:
            selected = next((tool for tool in tools if tool.get("name") == tool_name), None)
            if selected is None:
                raise ValueError(f"未知 MCP 工具：{tool_name}")
            validated = arguments or {}
            validate_schema(validated, selected.get("inputSchema"))
            call_id = send("tools/call", {"name": tool_name, "arguments": validated})
            call_result = read_response(messages, call_id, reader_error)
            if not isinstance(call_result, dict):
                raise RuntimeError("MCP tools/call 返回格式无效")
            if "isError" in call_result and not isinstance(call_result["isError"], bool):
                raise RuntimeError("MCP tools/call 的 isError 格式无效")
        return tools, call_result
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        try:
            if proc.stdin:
                proc.stdin.close()
        except OSError:
            # The process is already terminated, so a close failure is harmless.
            pass


def result_text(result: dict) -> str:
    parts = []
    content = result.get("content")
    if content is not None:
        if not isinstance(content, list):
            raise RuntimeError("MCP tools/call 返回的 content 格式无效")
        for index, item in enumerate(content):
            if not isinstance(item, dict):
                raise RuntimeError(f"MCP tools/call 返回了无效的 content[{index}]")
            item_type = item.get("type")
            if item_type == "text" and isinstance(item.get("text"), str):
                parts.append(item["text"])
            elif item_type in {"image", "audio"}:
                mime = item.get("mimeType") if isinstance(item.get("mimeType"), str) else "unknown"
                parts.append(f"[{item_type}: {mime}]")
            elif item_type == "resource":
                resource = item.get("resource") if isinstance(item.get("resource"), dict) else {}
                uri = resource.get("uri") if isinstance(resource.get("uri"), str) else ""
                parts.append(f"[resource: {uri}]" if uri else "[resource]")
            elif item_type == "resource_link":
                uri = item.get("uri") if isinstance(item.get("uri"), str) else ""
                parts.append(f"[resource link: {uri}]" if uri else "[resource link]")
            else:
                parts.append(json.dumps(item, ensure_ascii=False))
    structured = result.get("structuredContent")
    if structured is not None:
        if not isinstance(structured, dict):
            raise RuntimeError("MCP tools/call 返回的 structuredContent 格式无效")
        parts.append(json.dumps(structured, ensure_ascii=False, indent=2))
    return "\n".join(parts) if parts else json.dumps(result, ensure_ascii=False, indent=2)


def error_html(title: str, message: str) -> str:
    return (
        f'<div class="error"><strong>{esc(title)}</strong>'
        f'<div class="error-message">{esc(message)}</div></div>'
    )


def request_params(method: str) -> dict[str, str]:
    if method == "GET":
        parsed = parse_qs(os.environ.get("QUERY_STRING", ""), keep_blank_values=True)
        return {key: values[-1] for key, values in parsed.items() if values}
    content_type = os.environ.get("CONTENT_TYPE", "").split(";")[0].strip().lower()
    if content_type != "application/x-www-form-urlencoded":
        raise HttpError("Content-Type 必须为 application/x-www-form-urlencoded", "415 Unsupported Media Type")
    raw_length = os.environ.get("CONTENT_LENGTH", "0").strip() or "0"
    try:
        length = int(raw_length)
    except ValueError:
        raise HttpError("无效的 CONTENT_LENGTH") from None
    if length < 0 or length > MAX_BODY_BYTES:
        raise HttpError("请求体过大或长度无效")
    raw = sys.stdin.buffer.read(length)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HttpError("请求体不是合法的 UTF-8") from None
    parsed = parse_qs(text, keep_blank_values=True)
    return {key: values[-1] for key, values in parsed.items() if values}


def default_value(schema: object) -> object:
    if not isinstance(schema, dict):
        return None
    if "default" in schema:
        return schema["default"]
    choices = schema.get("enum")
    if isinstance(choices, list) and choices:
        if "success" in choices:
            return "success"
        return next((choice for choice in choices if choice is not None), choices[0])
    for keyword in ("anyOf", "oneOf"):
        branches = schema.get(keyword)
        if isinstance(branches, list):
            for branch in branches:
                if isinstance(branch, dict) and branch.get("type") != "null":
                    return default_value(branch)
    schema_type = schema.get("type")
    if isinstance(schema_type, list):
        schema_type = next((item for item in schema_type if item != "null"), None)
    if schema_type == "object" or isinstance(schema.get("properties"), dict):
        return default_arguments(schema)
    if schema_type == "array":
        return []
    if schema_type in ("integer", "number"):
        return 0
    if schema_type == "boolean":
        return False
    if schema_type == "string":
        return ""
    return None


def default_arguments(schema: object) -> dict:
    if not isinstance(schema, dict):
        return {}
    properties = schema.get("properties")
    required = schema.get("required")
    if not isinstance(properties, dict) or not isinstance(required, list):
        return {}
    return {
        name: default_value(properties[name])
        for name in required
        if isinstance(name, str) and name in properties
    }


def render_tools(tools: list[dict], script: str, result: tuple[str, str] | None = None) -> str:
    if not tools:
        return '<div class="empty">服务器没有提供工具</div>'
    cards = []
    for index, tool in enumerate(tools):
        name = tool["name"]
        description = tool.get("description") if isinstance(tool.get("description"), str) else ""
        schema = json.dumps(tool.get("inputSchema", {}), ensure_ascii=False, indent=2)
        defaults = json.dumps(default_arguments(tool.get("inputSchema", {})), ensure_ascii=False, indent=2)
        description_html = f'<p class="description">{esc(description)}</p>' if description else ""
        result_html = result[1] if result is not None and result[0] == name else ""
        heading_id = f"tool-title-{index}"
        cards.append(f"""
<section class="card" aria-labelledby="{heading_id}">
  <div class="card-head"><h2 id="{heading_id}">{esc(name)}</h2></div>
  <div class="card-body padded">
    {description_html}
    <pre class="schema">{esc(schema)}</pre>
    <form class="call-form" method="post" action="{esc(script)}" data-partial>
      <input type="hidden" name="tool" value="{esc(name)}">
      <label class="field-label" for="args-{index}">参数 JSON：{esc(name)}</label>
      <textarea id="args-{index}" name="arguments" rows="3" spellcheck="false">{esc(defaults)}</textarea>
      <div class="form-actions"><button class="button" type="submit">调用 {esc(name)}</button></div>
    </form>
    <div class="call-result" aria-live="polite">{result_html}</div>
  </div>
</section>""")
    return f'<div class="tool-list">{"".join(cards)}</div>'


def render_call_result(tool_name: str, result: dict) -> str:
    text = result_text(result)
    if result.get("isError") is True:
        return error_html("工具调用失败", text)
    return f"""
<section class="card result" aria-labelledby="result-title">
  <div class="result-head"><h2 id="result-title">调用结果</h2><span class="detail-meta">{esc(tool_name)}</span></div>
  <pre class="output">{esc(text)}</pre>
</section>"""


def html_response(body: str, status: str | None = None, allow: str | None = None, partial: bool = False) -> None:
    doc = body if partial else f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MCP 工具 · CGI</title>
<style>{CSS}</style>
</head>
<body><main class="wrap">{body}<div class="footer"><code>cli-cgi</code> MCP example</div></main><script>{SCRIPT}</script></body>
</html>
"""
    headers = "Content-Type: text/html; charset=utf-8\n"
    if status:
        headers += f"Status: {status}\n"
    if allow:
        headers += f"Allow: {allow}\n"
    sys.stdout.buffer.write((headers + "\n" + doc).encode("utf-8"))


def render_cgi() -> int:
    method = os.environ.get("REQUEST_METHOD", "GET").upper()
    partial = os.environ.get("HTTP_X_CGI_PARTIAL") == "1"
    script = os.environ.get("SCRIPT_NAME", "/mcp-example.py")
    if not script.startswith("/"):
        script = "/" + script
    host = socket.gethostname()
    updated = datetime.now().strftime("%H:%M:%S")
    page_head = f"""
<div class="topbar">
  <div class="brand"><span class="brand-icon">mcp</span><span>MCP 客户端</span></div>
  <span class="host">{esc(host)}</span>
</div>
<div class="hero">
  <div>
    <div class="eyebrow">Tool browser</div>
    <h1>MCP 工具</h1>
    <div class="subtitle">来自 MCP 服务器 · 更新于 {esc(updated)}</div>
  </div>
  <a class="refresh" href="{esc(script)}">↻ 刷新</a>
</div>
"""
    status = None
    allow = None
    fragment = ""
    try:
        if method not in {"GET", "POST"}:
            raise HttpError("只支持 GET 和 POST 请求", "405 Method Not Allowed", "GET, POST")
        params = request_params(method)
        command = env_command("MCP_SERVER_COMMAND") or DEFAULT_MCP_SERVER_COMMAND
        tool_name = None
        arguments = None
        if method == "POST":
            tool_name = params.get("tool", "").strip()
            if not tool_name:
                raise ValueError("缺少 tool 参数")
            raw_arguments = params.get("arguments", "{}").strip() or "{}"
            try:
                parsed = json.loads(raw_arguments)
            except json.JSONDecodeError:
                raise ValueError("arguments 必须是合法的 JSON 对象") from None
            if not isinstance(parsed, dict):
                raise ValueError("arguments 必须是 JSON 对象")
            arguments = parsed
        tools, call_result = mcp_session(command, tool_name, arguments)
        if call_result is not None and call_result.get("isError") is True:
            status = "500 Internal Server Error"
        result_html = render_call_result(tool_name, call_result) if tool_name is not None and call_result is not None else ""
        result_for = (tool_name, result_html) if tool_name is not None and call_result is not None else None
        tools_html = render_tools(tools, script, result_for)
        content = tools_html
        fragment = result_html if method == "POST" else tools_html
    except HttpError as error:
        status = error.status
        allow = error.allow
        content = error_html("请求失败", str(error))
        fragment = content
    except ValueError as error:
        status = "400 Bad Request"
        content = error_html("请求失败", str(error))
        fragment = content
    except Exception as error:
        status = "500 Internal Server Error"
        content = error_html("请求失败", str(error))
        fragment = content
    html_response(fragment if partial else page_head + content, status, allow, partial=partial)
    return 0


def main() -> int:
    if len(sys.argv) > 1:
        print(f"usage: {sys.argv[0]}", file=sys.stderr)
        return 2
    return render_cgi()


if __name__ == "__main__":
    raise SystemExit(main())
