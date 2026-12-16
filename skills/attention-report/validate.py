#!/usr/bin/env python3
"""校验 attention-report 里的 Markdown 引用链接。

用法: validate.py <report.md>
引用链接形如 [path:start-end](path#Lstart-Lend) 或 [path:line](path#Lline)。
本地链接目标文件不存在、行号片段格式无效或行号越界时，逐条列出并退出码 1。
"""
import os
import re
import sys
from urllib.parse import unquote

LINK_START = re.compile(r"(?<!!)\[[^\]]*\]\(\s*")
LINE_FRAGMENT = re.compile(r"^L(\d+)(?:-L(\d+))?$")


def markdown_links(line):
    for match in LINK_START.finditer(line):
        pos = match.end()
        if pos < len(line) and line[pos] == "<":
            end = line.find(">", pos + 1)
            if end < 0:
                continue
            target = line[pos + 1:end]
            pos = end + 1
        else:
            start = pos
            depth = 0
            while pos < len(line):
                ch = line[pos]
                if ch == "\\" and pos + 1 < len(line):
                    pos += 2
                    continue
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    if depth == 0:
                        break
                    depth -= 1
                elif ch in " \t" and depth == 0:
                    break
                pos += 1
            target = re.sub(r"\\([()])", r"\1", line[start:pos])
        while pos < len(line) and line[pos] in " \t":
            pos += 1
        if pos < len(line) and line[pos] in "\"'":
            end = line.find(line[pos], pos + 1)
            if end < 0:
                continue
            pos = end + 1
            while pos < len(line) and line[pos] in " \t":
                pos += 1
        if pos >= len(line) or line[pos] != ")":
            continue
        yield target


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: validate.py <report.md>")
    report = sys.argv[1]
    base = os.path.dirname(os.path.abspath(report))
    problems = []
    with open(report, encoding="utf-8") as f:
        lines = f.read().splitlines()

    for i, line in enumerate(lines, 1):
        for target in markdown_links(line):
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
                continue
            path, _, fragment = target.partition("#")
            path = unquote(path)
            if not path:
                continue
            full = os.path.join(base, path)
            if not os.path.isfile(full):
                problems.append((i, f"目标不存在: {path}"))
                continue
            if not fragment or not fragment.startswith("L"):
                continue
            m = LINE_FRAGMENT.match(fragment)
            if not m:
                problems.append((i, f"行号格式无效: {target}"))
                continue
            start = int(m.group(1))
            end = int(m.group(2) or start)
            with open(full, encoding="utf-8", errors="replace") as f:
                total = sum(1 for _ in f)
            if start < 1 or start > end or end > total:
                problems.append(
                    (i, f"行号越界: {path}:{start}-{end} (文件共 {total} 行)")
                )

    for line_no, msg in problems:
        print(f"{report}:{line_no}: {msg}")
    if problems:
        sys.exit(1)
    print(f"OK: 全部代码引用有效 ({report})")


if __name__ == "__main__":
    main()
