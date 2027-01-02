#!/usr/bin/env python3
"""Example standard CGI app wrapping `ps` as a live process TOP view.

CGI mode reads QUERY_STRING and prints an HTML response (filter=all|running|high).
The page refreshes every second, replacing only the results fragment when
JavaScript is available; the refresh link reloads the full page otherwise.
No login is needed, so the app has no `auth` subcommand.
"""
from __future__ import annotations

import html
import os
import socket
import subprocess
import sys
from datetime import datetime
from urllib.parse import parse_qs, urlencode

FILTERS = {"all", "running", "high"}
TOP_LIMIT = 50
CPU_WARN = 10.0
CPU_BAD = 50.0
PS_COMMAND = ["ps", "-eo", "pid=,user=,pcpu=,pmem=,rss=,etime=,stat=,args="]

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
a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 6px; }
code {
  font-family: var(--font-mono);
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--surface);
  font-size: 12px;
}
.wrap { max-width: 1180px; margin: 0 auto; padding: 0 16px 40px; }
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
  width: 24px;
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
.filters {
  display: flex;
  gap: 16px;
  overflow-x: auto;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--border);
}
.filter {
  flex: none;
  margin-bottom: -1px;
  padding: 8px 2px;
  border-bottom: 2px solid transparent;
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  background: transparent;
  white-space: nowrap;
}
.filter:hover { color: var(--fg); text-decoration: none; }
.filter.active { border-bottom-color: var(--accent); color: var(--fg); font-weight: 600; }
.stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  overflow: hidden;
  margin-bottom: 16px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--bg);
}
.stat { padding: 12px 16px; border-right: 1px solid var(--border); }
.stat:last-child { border-right: 0; }
.stat-label { color: var(--muted); font-size: 12px; }
.stat-value { margin-top: 2px; font-size: 20px; font-weight: 600; line-height: 1.25; font-variant-numeric: tabular-nums; }
.stat-value.good { color: var(--green); }
.stat-value.warn { color: var(--yellow); }
.stat-value.bad { color: var(--red); }
.table-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.count, .updated { color: var(--muted); font-size: 12px; white-space: nowrap; }
.updated { font-variant-numeric: tabular-nums; }
.card {
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--bg);
}
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: 9px 12px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: middle; }
th { background: var(--surface); color: var(--muted); font-size: 12px; font-weight: 600; white-space: nowrap; }
th.num, td.num { text-align: right; }
tr:last-child td { border-bottom: 0; }
tbody tr:hover { background: var(--surface); }
.pid { color: var(--muted); font-family: var(--font-mono); font-size: 12px; white-space: nowrap; }
.user { color: var(--muted); font-size: 12px; white-space: nowrap; }
.cpu { font-variant-numeric: tabular-nums; white-space: nowrap; }
.cpu.hot { color: var(--red); font-weight: 600; }
.elapsed { color: var(--muted); font-family: var(--font-mono); font-size: 12px; white-space: nowrap; }
.state { font-family: var(--font-mono); font-size: 12px; white-space: nowrap; }
.state.running { color: var(--green); font-weight: 600; }
td.command { min-width: 280px; max-width: 520px; }
.command-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-mono);
  font-size: 12px;
}
.empty { padding: 32px 16px; color: var(--muted); text-align: center; }
.error {
  padding: 12px 16px;
  border: 1px solid var(--red);
  border-radius: 6px;
  background: var(--red-soft);
  color: var(--fg);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.footer { margin-top: 20px; padding-top: 12px; border-top: 1px solid var(--border); color: var(--muted); font-size: 12px; text-align: center; }
@media (max-width: 720px) {
  .stats { grid-template-columns: 1fr; }
  .stat { border-right: 0; border-bottom: 1px solid var(--border); }
  .stat:last-child { border-bottom: 0; }
  .hero { flex-direction: column; }
}
""".strip()

SCRIPT = """
(() => {
  const results = document.getElementById('results');
  if (!results) return;
  const refresh = document.querySelector('a.refresh');
  let current = new URL(window.location.href);
  let controller = null;
  let lastError = null;
  async function load(url, updateUrl) {
    if (controller) controller.abort();
    const request = new AbortController();
    controller = request;
    results.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(url, {
        headers: { 'X-CGI-Partial': '1' },
        signal: request.signal,
      });
      const type = response.headers.get('Content-Type') || '';
      const text = await response.text();
      if (controller !== request) return;
      if (!type.includes('text/html')) throw new Error(text.trim() || `HTTP ${response.status}`);
      const tableWrap = results.querySelector('.table-wrap');
      const scrollLeft = tableWrap ? tableWrap.scrollLeft : 0;
      if (response.ok) {
        results.innerHTML = text;
        const nextTableWrap = results.querySelector('.table-wrap');
        if (nextTableWrap) nextTableWrap.scrollLeft = scrollLeft;
        lastError = null;
        if (updateUrl) {
          current = new URL(url, window.location.href);
          history.replaceState(null, '', current.href);
          if (refresh) refresh.href = current.href;
          const selected = current.searchParams.get('filter') || 'all';
          document.querySelectorAll('a[data-filter]').forEach((link) => {
            const active = link.dataset.filter === selected;
            link.classList.toggle('active', active);
            if (active) link.setAttribute('aria-current', 'page');
            else link.removeAttribute('aria-current');
          });
        }
      } else if (text !== lastError) {
        // Keep identical poll errors in place so role="alert" is not re-announced every tick.
        results.innerHTML = text;
        lastError = text;
      }
    } catch (error) {
      if (controller !== request || (error instanceof DOMException && error.name === 'AbortError')) return;
      const message = error instanceof Error ? error.message : '请求失败';
      if (message === lastError) return;
      const box = document.createElement('div');
      box.className = 'error';
      box.setAttribute('role', 'alert');
      box.textContent = message;
      results.replaceChildren(box);
      lastError = message;
    } finally {
      if (controller === request) {
        controller = null;
        results.removeAttribute('aria-busy');
      }
    }
  }
  document.addEventListener('click', (event) => {
    if (!(event.target instanceof Element)) return;
    const link = event.target.closest('a[data-partial]');
    if (!(link instanceof HTMLAnchorElement) || event.defaultPrevented || event.button !== 0
      || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    void load(link.href, true);
  });
  window.setInterval(() => {
    if (document.hidden || controller) return;
    void load(current.href, false);
  }, 1000);
})();
""".strip()


def esc(value: object) -> str:
    """Keep one escaping contract: None is empty; all text and attributes are quote-escaped."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def validate_filter(value: object) -> str:
    if not isinstance(value, str) or value not in FILTERS:
        raise ValueError("filter must be all, running, or high")
    return value


def filter_link(selected: str | None, value: str, href: str, label: str) -> str:
    active = selected == value
    current = " active" if active else ""
    aria = ' aria-current="page"' if active else ""
    return (
        f'<a class="filter{current}"{aria} href="{esc(href)}" '
        f'data-filter="{esc(value)}" data-partial>{esc(label)}</a>'
    )


def parse_ps(output: str) -> list[dict]:
    rows = []
    # Malformed rows are skipped so one bad line does not hide the table;
    # collect_processes still fails when no usable rows remain.
    for line in output.splitlines():
        parts = line.split(None, 7)
        if len(parts) != 8:
            continue
        pid, user, pcpu, pmem, rss, etime, stat, args = parts
        try:
            row = {
                "pid": int(pid),
                "user": user,
                "cpu": max(0.0, float(pcpu)),
                "mem": max(0.0, min(100.0, float(pmem))),
                "rss": max(0, int(rss)),
                "etime": etime,
                "stat": stat,
                "args": args.strip(),
            }
        except ValueError:
            continue
        rows.append(row)
    return rows


def human_size(kb: int) -> str:
    size = float(kb)
    for unit in ["KB", "MB", "GB", "TB"]:
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "KB" else f"{size:.1f} {unit}"
        size /= 1024


def cpu_class(cpu: float) -> str:
    if cpu >= CPU_BAD:
        return "bad"
    if cpu >= CPU_WARN:
        return "warn"
    return "good"


def collect_processes() -> tuple[list[dict], list[dict]]:
    env = {**os.environ, "LC_ALL": "C"}
    proc = subprocess.run(PS_COMMAND, capture_output=True, text=True, timeout=10, env=env)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"ps exited with {proc.returncode}")
    rows = parse_ps(proc.stdout)
    if not rows:
        raise RuntimeError("ps returned no processes")
    rows.sort(key=lambda row: (row["cpu"], row["mem"], -row["pid"]), reverse=True)
    running = [row for row in rows if row["stat"].startswith("R")]
    return rows, running


def html_response(
    body: str,
    status: str | None = None,
    allow: str | None = None,
    partial: bool = False,
) -> None:
    # Error pages stay static; polling a failing URL would retry indefinitely.
    script = "" if status else f"<script>{SCRIPT}</script>"
    doc = body if partial else f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>进程 TOP · CGI</title>
<style>{CSS}</style>
</head>
<body><main class="wrap">{body}</main>{script}</body>
</html>
"""
    headers = "Content-Type: text/html; charset=utf-8\nCache-Control: no-store\n"
    if status:
        headers += f"Status: {status}\n"
    if allow:
        headers += f"Allow: {allow}\n"
    sys.stdout.buffer.write((headers + "\n" + doc).encode("utf-8"))


def render_cgi() -> int:
    method = os.environ.get("REQUEST_METHOD", "GET").upper()
    query = parse_qs(os.environ.get("QUERY_STRING", ""), keep_blank_values=True)
    partial = os.environ.get("HTTP_X_CGI_PARTIAL") == "1"
    script = os.environ.get("SCRIPT_NAME", "/cli-example.py")
    if not script.startswith("/"):
        script = "/" + script

    def link(**params: object) -> str:
        query_text = urlencode({key: str(value) for key, value in params.items() if value not in (None, "")})
        return script + (f"?{query_text}" if query_text else "")

    status = None
    allow = None
    selected = None
    content = ""
    if method != "GET":
        status = "405 Method Not Allowed"
        allow = "GET"
        content = '<div class="error" role="alert">只支持 GET 请求</div>'
    else:
        try:
            selected = validate_filter((query.get("filter") or ["all"])[-1])
            rows, running = collect_processes()
            high = [row for row in rows if row["cpu"] >= CPU_WARN]
            if selected == "running":
                matching = running
            elif selected == "high":
                matching = high
            else:
                matching = rows
            visible = matching[:TOP_LIMIT]
            max_cpu = max(row["cpu"] for row in rows)
            max_class = cpu_class(max_cpu)
            row_html = []
            for row in visible:
                hot_class = " hot" if row["cpu"] >= CPU_WARN else ""
                running_class = " running" if row["stat"].startswith("R") else ""
                row_html.append(f"""
<tr>
  <td class="num pid">{row["pid"]}</td>
  <td class="user">{esc(row["user"])}</td>
  <td class="num cpu{hot_class}">{row["cpu"]:.1f}%</td>
  <td class="num">{row["mem"]:.1f}%</td>
  <td class="num">{esc(human_size(row["rss"]))}</td>
  <td class="elapsed">{esc(row["etime"])}</td>
  <td class="state{running_class}">{esc(row["stat"])}</td>
  <td class="command" title="{esc(row["args"])}"><div class="command-text">{esc(row["args"])}</div></td>
</tr>""")
            table = (
                f'<div class="table-wrap"><table><thead><tr>'
                f'<th class="num">PID</th><th>用户</th><th class="num">CPU</th><th class="num">内存</th>'
                f'<th class="num">RSS</th><th>运行时长</th><th>状态</th><th>命令</th>'
                f'</tr></thead><tbody>{"".join(row_html)}</tbody></table></div>'
                if row_html else '<div class="empty">没有符合条件的进程</div>'
            )
            updated = datetime.now().strftime("%H:%M:%S")
            content = f"""
<div class="stats">
  <div class="stat"><div class="stat-label">进程总数</div><div class="stat-value">{len(rows)}</div></div>
  <div class="stat"><div class="stat-label">最高 CPU</div><div class="stat-value {max_class}">{max_cpu:.1f}%</div></div>
  <div class="stat"><div class="stat-label">运行中</div><div class="stat-value">{len(running)}</div></div>
</div>
<div class="table-meta">
  <span class="count">显示 {len(visible)} / {len(rows)} 个进程</span>
  <span class="updated">更新于 {esc(updated)}</span>
</div>
<section class="card">{table}</section>
"""
        except ValueError as error:
            content = f'<div class="error" role="alert">{esc(error)}</div>'
            status = "400 Bad Request"
        except Exception as error:
            content = f'<div class="error" role="alert">{esc(error)}</div>'
            status = "500 Internal Server Error"
    if partial:
        body = content
    else:
        host = socket.gethostname()
        refresh_filter = selected or "all"
        if status is None:
            subtitle = "来自 <code>ps</code> · 每秒自动刷新 · 按 CPU 降序"
            footer = "<code>cli-cgi</code> example · 每秒刷新进程列表"
        else:
            subtitle = "来自 <code>ps</code> · 当前请求失败"
            footer = "<code>cli-cgi</code> example · 点击立即刷新或切换筛选重试"
        body = f"""
<div class="topbar">
  <div class="brand"><span class="brand-icon">ps</span><span>proc.view</span></div>
  <span class="host">{esc(host)}</span>
</div>
<div class="hero">
  <div>
    <div class="eyebrow">System overview</div>
    <h1>进程 TOP</h1>
    <div class="subtitle">{subtitle}</div>
  </div>
  <a class="refresh" href="{esc(link(filter=refresh_filter))}" data-partial>↻ 立即刷新</a>
</div>
<nav class="filters" aria-label="筛选">
  {filter_link(selected, 'all', link(filter='all'), '全部')}
  {filter_link(selected, 'running', link(filter='running'), '运行中')}
  {filter_link(selected, 'high', link(filter='high'), f'高 CPU ≥{CPU_WARN:g}%')}
</nav>
<div id="results">{content}</div>
<div class="footer">{footer}</div>
"""
    html_response(body, status, allow, partial=partial)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(f"usage: {sys.argv[0]}", file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(render_cgi())
