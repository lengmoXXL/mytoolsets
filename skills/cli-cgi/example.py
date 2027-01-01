#!/usr/bin/env python3
"""Example CLI-to-CGI page for the WangCai preview plugin.

Open with `cgi://example.py`, or open the file and click 运行CGI.
Query: filter=all|high.
"""
from __future__ import annotations

import html
import os
import re
import socket
import subprocess
import sys
from datetime import datetime
from urllib.parse import parse_qs, urlencode

DF_ROW_RE = re.compile(r"^(.*?)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)%\s+(.+)$")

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
code { font-family: var(--font-mono); }
code { padding: 1px 5px; border-radius: 4px; background: var(--surface); font-size: 12px; }
.wrap { max-width: 1012px; margin: 0 auto; padding: 0 16px 40px; }
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 0;
  border-bottom: 1px solid var(--border);
}
.brand { display: flex; align-items: center; gap: 8px; font-size: 14px; font-weight: 600; }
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
  padding: 2px 8px;
  border: 1px solid var(--border);
  border-radius: 2em;
  color: var(--muted);
  font-size: 12px;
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
.stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  overflow: hidden;
  margin-bottom: 20px;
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
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  border-bottom: 1px solid var(--border);
}
.filters { display: flex; gap: 16px; }
.filter {
  margin-bottom: -1px;
  padding: 8px 2px;
  border-bottom: 2px solid transparent;
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  background: transparent;
}
.filter:hover { color: var(--fg); text-decoration: none; }
.filter.active { border-bottom-color: var(--accent); color: var(--fg); font-weight: 600; }
.count { color: var(--muted); font-size: 12px; }
.card {
  overflow: hidden;
  border: 1px solid var(--border);
  border-top: 0;
  border-radius: 0 0 6px 6px;
  background: var(--bg);
}
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: 10px 16px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: middle; }
th { background: var(--surface); color: var(--muted); font-size: 12px; font-weight: 600; white-space: nowrap; }
tr:last-child td { border-bottom: 0; }
tbody tr:hover { background: var(--surface); }
.fs { font-family: var(--font-mono); font-size: 12px; font-weight: 500; }
.mount { color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
.usage { min-width: 190px; }
.usage-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 5px; font-size: 12px; font-variant-numeric: tabular-nums; }
.track { height: 6px; overflow: hidden; border-radius: 3px; background: var(--overlay); }
.bar { height: 100%; border-radius: inherit; background: var(--green); }
.bar.warn { background: var(--yellow); }
.bar.bad { background: var(--red); }
.sizes { color: var(--muted); font-size: 12px; white-space: nowrap; font-variant-numeric: tabular-nums; }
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
  .toolbar { align-items: flex-start; flex-direction: column; gap: 6px; padding-bottom: 8px; }
  .sizes { white-space: normal; }
}
""".strip()


def esc(value: object) -> str:
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def parse_df(output: str) -> list[dict]:
    rows = []
    for line in output.splitlines():
        match = DF_ROW_RE.match(line.strip())
        if not match:
            continue
        filesystem, _blocks, used, available, capacity, mount = match.groups()
        rows.append({
            "filesystem": filesystem.strip(),
            "mount": mount.strip(),
            "percent": max(0, min(100, int(capacity))),
            "used": int(used),
            "free": int(available),
        })
    return rows


def human_size(kb: int) -> str:
    size = float(kb)
    for unit in ["KB", "MB", "GB", "TB"]:
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "KB" else f"{size:.1f} {unit}"
        size /= 1024


def main() -> int:
    query = parse_qs(os.environ.get("QUERY_STRING", ""))
    selected = (query.get("filter") or ["all"])[-1]
    if selected not in {"all", "high"}:
        selected = "all"
    script = os.environ.get("SCRIPT_NAME", "/example.py").lstrip("/") or "example.py"

    def link(**params: object) -> str:
        query_text = urlencode({key: str(value) for key, value in params.items() if value not in (None, "")})
        return f"cgi://{script}" + (f"?{query_text}" if query_text else "")

    body = ""
    try:
        proc = subprocess.run(["df", "-Pk"], capture_output=True, text=True, timeout=10)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or f"df exited with {proc.returncode}")
        rows = parse_df(proc.stdout)
        if not rows:
            raise RuntimeError("df returned no filesystems")
        high = [row for row in rows if row["percent"] >= 80]
        visible = high if selected == "high" else rows
        max_percent = max(row["percent"] for row in rows)
        max_class = "bad" if max_percent >= 90 else ("warn" if max_percent >= 80 else "good")
        row_html = []
        for row in visible:
            percent = row["percent"]
            cls = "bad" if percent >= 90 else ("warn" if percent >= 80 else "good")
            row_html.append(f"""
<tr>
  <td class="fs">{esc(row["filesystem"])}</td>
  <td class="mount">{esc(row["mount"])}</td>
  <td class="usage">
    <div class="usage-head"><span>使用率</span><b>{percent}%</b></div>
    <div class="track"><div class="bar {cls}" style="width:{percent}%"></div></div>
  </td>
  <td class="sizes">已用 {esc(human_size(row["used"]))} / 可用 {esc(human_size(row["free"]))}</td>
</tr>""")
        table = (
            f'<div class="table-wrap"><table><thead><tr><th>文件系统</th><th>挂载点</th><th>使用率</th><th>容量</th></tr></thead>'
            f'<tbody>{"".join(row_html)}</tbody></table></div>'
            if row_html else '<div class="empty">没有符合条件的文件系统</div>'
        )
        host = socket.gethostname()
        updated = datetime.now().strftime("%H:%M:%S")
        body = f"""
<div class="topbar">
  <div class="brand"><span class="brand-icon">df</span><span>disk.view</span></div>
  <span class="host">{esc(host)}</span>
</div>
<div class="hero">
  <div>
    <div class="eyebrow">System overview</div>
    <h1>磁盘使用</h1>
    <div class="subtitle">来自 <code>df -Pk</code> · 更新于 {esc(updated)}</div>
  </div>
  <a class="refresh" href="{esc(link(filter=selected))}">↻ 刷新</a>
</div>
<div class="stats">
  <div class="stat"><div class="stat-label">文件系统</div><div class="stat-value">{len(rows)}</div></div>
  <div class="stat"><div class="stat-label">最高使用率</div><div class="stat-value {max_class}">{max_percent}%</div></div>
  <div class="stat"><div class="stat-label">高占用 ≥80%</div><div class="stat-value {'bad' if high else 'good'}">{len(high)}</div></div>
</div>
<div class="toolbar">
  <div class="filters">
    <a class="filter{' active' if selected == 'all' else ''}" href="{esc(link(filter='all'))}">全部</a>
    <a class="filter{' active' if selected == 'high' else ''}" href="{esc(link(filter='high'))}">高占用 ≥80%</a>
  </div>
  <span class="count">{len(visible)} / {len(rows)} 个文件系统</span>
</div>
<section class="card">{table}</section>
<div class="footer"><code>cli-cgi</code> example · 点击筛选不会丢失当前视图</div>
"""
    except Exception as error:
        body = f'<div class="error">{esc(error)}</div>'

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>磁盘使用 · cli-cgi</title>
<style>{CSS}</style>
</head>
<body><main class="wrap">{body}</main></body>
</html>
"""
    sys.stdout.buffer.write(("Content-Type: text/html; charset=utf-8\n\n" + doc).encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
