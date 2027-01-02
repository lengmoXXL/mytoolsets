#!/usr/bin/env python3
"""校验 doc-writing 文档里的 HTML 引用链接、页内锚点与外部资源。

用法: validate.py <document.html>
代码引用应指向远程仓库并固定到提交，行号片段形如 #L42 或 #L42-L58。
出现本地文件链接、未固定到提交的代码链接、行号片段格式无效或区间倒置、页内锚点或
label 的 for 没有对应 id（空片段和 top 回到文档开头，不算）、或页面加载非内联资源时，
逐条列出并退出码 1。
"""
import re
import sys
from html.parser import HTMLParser
from urllib.parse import unquote

LINE_FRAGMENT = re.compile(r"^L([1-9]\d*)(?:-L?([1-9]\d*))?$")
LINE_START = re.compile(r"^L\d")
EXTERNAL = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")
COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
RESOURCE_ATTRS = {
    "link": ("href",),
    "script": ("src",),
    "img": ("src",),
    "iframe": ("src",),
    "video": ("src", "poster"),
    "audio": ("src",),
    "source": ("src",),
    "embed": ("src",),
    "object": ("data",),
    "image": ("href", "xlink:href"),
    "use": ("href", "xlink:href"),
}
CSS_URL = re.compile(r"""url\(\s*['"]?([^'")\s]+)|@import\s+['"]([^'"]+)['"]""")
SRCSET = re.compile(r"([^\s,]+(?:,[^\s,]+)*)(?:\s+[^,]*)?(?:,|$)")


class DocumentParser(HTMLParser):
    # Collects ids and (line, kind, target): links, label targets, loaded resources.
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()
        self.items = []
        self.in_style = False

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        for name, value in attrs:
            if not value:
                continue
            if name == "id":
                self.ids.add(value)
            elif tag == "a" and name == "href":
                self.items.append((line, "link", value))
            elif tag == "label" and name == "for":
                self.items.append((line, "label", value))
            elif name == "style":
                self.add_css(value, line)
            elif name == "srcset":
                self.items.extend(
                    (line, "resource", m.group(1)) for m in SRCSET.finditer(value)
                )
            elif name in RESOURCE_ATTRS.get(tag, ()):
                self.items.append((line, "resource", value))
        if tag == "style":
            self.in_style = True

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False

    def handle_data(self, data):
        if self.in_style:
            self.add_css(data, self.getpos()[0])

    def add_css(self, text, base_line):
        # A <style> block arrives as one chunk, so count newlines to find each line.
        for m in CSS_URL.finditer(text):
            line = base_line + text.count("\n", 0, m.start())
            self.items.append((line, "resource", m.group(1) or m.group(2)))


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: validate.py <document.html>")
    document = sys.argv[1]
    parser = DocumentParser()
    with open(document, encoding="utf-8") as f:
        parser.feed(f.read())

    problems = []
    for line, kind, target in parser.items:
        target = target.strip()
        if kind == "resource":
            if not target.startswith(("#", "data:")):
                problems.append((line, f"非内联资源: {target}"))
        elif kind == "label":
            if target not in parser.ids:
                problems.append((line, f"label 指向的 id 不存在: {target}"))
        elif target.startswith("#"):
            anchor = unquote(target[1:])
            if anchor and anchor.lower() != "top" and anchor not in parser.ids:
                problems.append((line, f"锚点不存在: {target}"))
        elif not EXTERNAL.match(target) or target.lower().startswith("file:"):
            problems.append((line, f"本地文件链接，代码引用应使用仓库链接: {target}"))
        else:
            url, _, fragment = target.partition("#")
            if "/blob/" in url:
                ref = url.split("/blob/", 1)[1].split("/", 1)[0]
                if not COMMIT.match(ref):
                    problems.append((line, f"代码链接未固定到提交: {target}"))
                if LINE_START.match(fragment):
                    m = LINE_FRAGMENT.match(fragment)
                    if not m:
                        problems.append((line, f"行号格式无效: {target}"))
                    elif int(m.group(1)) > int(m.group(2) or m.group(1)):
                        problems.append((line, f"行号区间倒置: {target}"))

    for line_no, msg in problems:
        print(f"{document}:{line_no}: {msg}")
    if problems:
        sys.exit(1)
    print(f"OK: 引用、锚点与资源检查通过 ({document})")


if __name__ == "__main__":
    main()
