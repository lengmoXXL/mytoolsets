#!/usr/bin/env python3

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

BASE_NAME = "cmds.txt"
USER_NAME = "cmds.user.txt"
HEADER = "# 命令词库补充（tools/cmds.py 维护）：模板<TAB>描述 新增或覆盖；- 模板 删除"

ENTRY = re.compile(r"^([^\t]+)\t(.+)$")
PLACEHOLDER = re.compile(r"<([A-Za-z_][A-Za-z0-9_]*)>")
LITERAL = re.compile(r"[!-~]+")


def die(message: str) -> int:
    print(f"错误: {message}", file=sys.stderr)
    return 1


def validate_template(template: str) -> str | None:
    if not template:
        return "模板为空"
    tokens = template.split(" ")
    if "" in tokens:
        return "模板首尾或中间有多余空格"
    for i, token in enumerate(tokens):
        if PLACEHOLDER.fullmatch(token):
            if i == 0:
                return "模板必须以命令名字面量开头"
        elif not LITERAL.fullmatch(token) or "<" in token or ">" in token:
            return f"非法 token: {token!r}（只能是可打印 ASCII，不含空格和尖括号）"
    return None


def validate_desc(desc: str) -> str | None:
    if not desc.strip():
        return "描述为空"
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in desc):
        return "描述含制表符或控制字符"
    return None


def new_node() -> dict:
    return {"lit": {}, "ph": None}


def conflicts(merged: dict[str, str]) -> list[str]:
    root = new_node()
    errors = []
    for template in merged:
        node = root
        for token in template.split(" "):
            placeholder = PLACEHOLDER.fullmatch(token)
            if placeholder:
                if node["ph"] is None:
                    node["ph"] = (placeholder.group(1), new_node())
                name, child = node["ph"]
                if name != placeholder.group(1):
                    errors.append(f"{template}: 占位符 <{placeholder.group(1)}> 与同位置的 <{name}> 冲突")
                    break
            else:
                child = node["lit"].setdefault(token, new_node())
            node = child
    return errors


def load_state(directory: Path) -> tuple[dict[str, str], list[list[str]]]:
    base: dict[str, str] = {}
    base_path = directory / BASE_NAME
    if not base_path.exists():
        raise ValueError(f"找不到基础词库 {base_path}")
    for line in base_path.read_text(encoding="utf-8").splitlines():
        entry = ENTRY.match(line)
        if entry:
            base[entry.group(1)] = entry.group(2)

    items: list[list[str]] = [["raw", HEADER, ""]]
    path = directory / USER_NAME
    if path.exists():
        items = []
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            entry = ENTRY.match(line)
            if entry:
                item = ["set", entry.group(1), entry.group(2)]
            elif line.startswith("- "):
                item = ["del", line[2:], ""]
            elif line.startswith("#") or not line.strip():
                item = ["raw", line, ""]
            else:
                raise ValueError(f"{path}:{n}: 无法解析: {line}")
            if item[0] != "raw":
                error = validate_template(item[1]) or (validate_desc(item[2]) if item[0] == "set" else None)
                if error:
                    raise ValueError(f"{path}:{n}: {error}")
            items.append(item)
    return base, items


def merge(base: dict[str, str], items: list[list[str]]) -> dict[str, str]:
    merged = dict(base)
    for kind, template, desc in items:
        if kind == "set":
            merged[template] = desc
        elif kind == "del":
            merged.pop(template, None)
    return merged


def write_user(path: Path, items: list[list[str]]) -> None:
    lines = []
    for kind, first, second in items:
        if kind == "set":
            lines.append(f"{first}\t{second}\n")
        elif kind == "del":
            lines.append(f"- {first}\n")
        else:
            lines.append(first + "\n")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("".join(lines), encoding="utf-8")
    os.replace(tmp, path)


def save(directory: Path, base: dict[str, str], items: list[list[str]]) -> int:
    merged = merge(base, items)
    errors = conflicts(merged)
    if errors:
        return die(errors[0])
    path = directory / USER_NAME
    write_user(path, items)
    print(f"已更新 {path}，合并后共 {len(merged)} 条，下次输入即生效")
    return 0


def command_list(args: argparse.Namespace) -> int:
    base, items = load_state(args.dir)
    for template, desc in merge(base, items).items():
        mark = "+" if base.get(template) != desc else " "
        print(f"{mark} {template}\t{desc}")
    return 0


def command_add(args: argparse.Namespace) -> int:
    base, items = load_state(args.dir)
    error = validate_template(args.template) or validate_desc(args.desc)
    if error:
        return die(error)
    if args.template in merge(base, items):
        return die(f"已存在: {args.template}（用 edit 修改）")
    items.append(["set", args.template, args.desc.strip()])
    return save(args.dir, base, items)


def command_rm(args: argparse.Namespace) -> int:
    base, items = load_state(args.dir)
    if args.template not in merge(base, items):
        return die(f"不存在: {args.template}")
    items = [item for item in items if not (item[0] == "set" and item[1] == args.template)]
    if args.template in base:
        items.append(["del", args.template, ""])
    return save(args.dir, base, items)


def command_edit(args: argparse.Namespace) -> int:
    base, items = load_state(args.dir)
    merged = merge(base, items)
    old = args.template
    if old not in merged:
        return die(f"不存在: {old}")
    new = args.new_template or old
    desc = merged[old] if args.desc is None else args.desc.strip()
    if (new, desc) == (old, merged[old]):
        return die("没有变化")
    error = validate_template(new) or validate_desc(desc)
    if error:
        return die(error)
    if new != old and new in merged:
        return die(f"已存在: {new}")
    out: list[list[str]] = []
    pos = None
    for item in items:
        if item[0] == "set" and item[1] == old:
            pos = len(out)
        else:
            out.append(item)
    if new != old and old in base:
        out.append(["del", old, ""])
        pos = None
    if pos is None:
        out.append(["set", new, desc])
    else:
        out.insert(pos, ["set", new, desc])
    return save(args.dir, base, out)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="管理「命令」方案的补充词库 cmds.user.txt，不改动仓库安装的 cmds.txt")
    parser.add_argument("--dir", type=Path, default=Path.home() / "Library" / "Rime", help="Rime 用户目录")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出合并后的词条（+ 表示补充词库新增或覆盖）")
    add = sub.add_parser("add", help="新增词条")
    add.add_argument("template")
    add.add_argument("desc")
    rm = sub.add_parser("rm", help="删除词条")
    rm.add_argument("template")
    edit = sub.add_parser("edit", help="修改词条的模板或描述")
    edit.add_argument("template")
    edit.add_argument("-t", "--template", dest="new_template", help="新模板")
    edit.add_argument("-d", "--desc", help="新描述")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    commands = {"list": command_list, "add": command_add, "rm": command_rm, "edit": command_edit}
    try:
        return commands[args.cmd](args)
    except ValueError as exc:
        return die(str(exc))


if __name__ == "__main__":
    sys.exit(main())
