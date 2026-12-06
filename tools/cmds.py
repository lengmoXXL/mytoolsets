#!/usr/bin/env python3

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

BASE_NAME = "cmds.txt"
USER_NAME = "cmds.user.txt"
HEADER = "# 命令词库补充（tools/cmds.py 维护）：路径 声明；路径:注释 声明并标注最后一个 token；- 路径 删除"

NOTE = re.compile(r"^(.*):([^:]+)$")
DELETE = re.compile(r"^- (.+)$")
PLACEHOLDER = re.compile(r"<([A-Za-z_][A-Za-z0-9_]*)>")
LITERAL = re.compile(r"[!-~]+")


def die(message: str) -> int:
    print(f"错误: {message}", file=sys.stderr)
    return 1


def validate_path(path: str) -> str | None:
    if not path:
        return "路径为空"
    if ":" in path:
        return "路径含冒号，会和注释混淆"
    if path.startswith("#"):
        return "路径以 # 开头，会和注释行混淆"
    tokens = path.split(" ")
    if "" in tokens:
        return "路径首尾或中间有多余空格"
    for i, token in enumerate(tokens):
        if PLACEHOLDER.fullmatch(token):
            if i == 0:
                return "路径必须以命令名字面量开头"
        elif not LITERAL.fullmatch(token) or "<" in token or ">" in token:
            return f"非法 token: {token!r}（只能是可打印 ASCII，不含空格和尖括号）"
    return None


def validate_note(path: str, text: str) -> str | None:
    error = validate_path(path)
    if error:
        return error
    if not text.strip():
        return "注释为空"
    if ":" in text:
        return "注释不能含冒号"
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text):
        return "注释含制表符或控制字符"
    return None


def new_node() -> dict:
    return {"lit": {}, "ph": None}


def conflicts(paths: list[str]) -> list[str]:
    root = new_node()
    errors = []
    for path in paths:
        node = root
        for token in path.split(" "):
            placeholder = PLACEHOLDER.fullmatch(token)
            if placeholder:
                if node["ph"] is None:
                    node["ph"] = (placeholder.group(1), new_node())
                name, child = node["ph"]
                if name != placeholder.group(1):
                    errors.append(f"{path}: 占位符 <{placeholder.group(1)}> 与同位置的 <{name}> 冲突")
                    break
            else:
                child = node["lit"].setdefault(token, new_node())
            node = child
    return errors


def parse_line(line: str) -> list[str]:
    """一行词库文本 -> [kind, first, second]；注释行和空行原样保留为 raw。"""
    if line.startswith("#") or not line.strip():
        return ["raw", line, ""]
    delete = DELETE.match(line)
    if delete:
        return ["del", delete.group(1), ""]
    note = NOTE.match(line)
    if note:
        return ["note", note.group(1), note.group(2)]
    return ["set", line, ""]


def read_items(path: Path) -> list[list[str]]:
    """逐行解析并校验词库文件；文件不存在时返回空列表。"""
    items: list[list[str]] = []
    if not path.exists():
        return items
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        item = parse_line(line)
        kind, first, second = item
        if kind == "raw":
            error = None
        elif kind == "note":
            error = validate_note(first, second)
        else:
            error = validate_path(first)
        if error:
            raise ValueError(f"{path}:{n}: {error}")
        items.append(item)
    return items


def merge(items: list[list[str]]) -> dict[str, str | None]:
    """按声明顺序合并：注释覆盖旧注释，无注释的声明不抹掉已有注释，删除行去掉路径。"""
    state: dict[str, str | None] = {}
    for kind, first, second in items:
        if kind == "del":
            state.pop(first, None)
        elif kind == "note":
            state[first] = second
        elif kind == "set":
            state.setdefault(first, None)
    return state


def load_state(directory: Path) -> tuple[list[list[str]], list[list[str]]]:
    base_path = directory / BASE_NAME
    if not base_path.exists():
        raise ValueError(f"找不到基础词库 {base_path}")
    base_items = read_items(base_path)
    items = read_items(directory / USER_NAME) or [["raw", HEADER, ""]]
    return base_items, items


def write_user(path: Path, items: list[list[str]]) -> None:
    lines = []
    for kind, first, second in items:
        if kind == "del":
            lines.append(f"- {first}\n")
        elif kind == "note":
            lines.append(f"{first}:{second}\n")
        else:
            lines.append(first + "\n")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("".join(lines), encoding="utf-8")
    os.replace(tmp, path)


def save(directory: Path, base_items: list[list[str]], items: list[list[str]]) -> int:
    merged = merge(base_items + items)
    errors = conflicts(list(merged))
    if errors:
        return die(errors[0])
    path = directory / USER_NAME
    write_user(path, items)
    print(f"已更新 {path}，合并后共 {len(merged)} 条，下次输入即生效")
    return 0


def command_list(args: argparse.Namespace) -> int:
    base_items, items = load_state(args.dir)
    base = merge(base_items)
    for path, note in merge(base_items + items).items():
        mark = "+" if path not in base or base[path] != note else " "
        print(f"{mark} {path}:{note}" if note else f"{mark} {path}")
    return 0


def command_add(args: argparse.Namespace) -> int:
    base_items, items = load_state(args.dir)
    error = validate_path(args.path)
    if error:
        return die(error)
    if args.path in merge(base_items + items):
        return die(f"已存在: {args.path}（用 note 加注释，用 rm 删除）")
    items.append(["set", args.path, ""])
    return save(args.dir, base_items, items)


def command_rm(args: argparse.Namespace) -> int:
    base_items, items = load_state(args.dir)
    if args.path not in merge(base_items + items):
        return die(f"不存在: {args.path}")
    items = [item for item in items if item[1] != args.path]
    if args.path in merge(base_items):
        items.append(["del", args.path, ""])
    return save(args.dir, base_items, items)


def command_edit(args: argparse.Namespace) -> int:
    base_items, items = load_state(args.dir)
    merged = merge(base_items + items)
    old = args.path
    if old not in merged:
        return die(f"不存在: {old}")
    new = args.new_path or old
    if new == old:
        return die("没有变化")
    error = validate_path(new)
    if error:
        return die(error)
    if new in merged:
        return die(f"已存在: {new}")
    items = [item for item in items if not (item[0] in ("set", "note") and item[1] == old)]
    if old in merge(base_items):
        items.append(["del", old, ""])
    note = merged[old]
    items.append(["note", new, note] if note else ["set", new, ""])
    return save(args.dir, base_items, items)


def command_note(args: argparse.Namespace) -> int:
    base_items, items = load_state(args.dir)
    if args.rm:
        if not any(item[0] == "note" and item[1] == args.path for item in items):
            return die(f"补充词库里没有 {args.path} 的注释")
        items = [item for item in items if not (item[0] == "note" and item[1] == args.path)]
    elif args.text is None:
        return die("需要注释文字或 --rm")
    else:
        error = validate_note(args.path, args.text)
        if error:
            return die(error)
        text = args.text.strip()
        if merge(base_items + items).get(args.path) == text:
            return die("没有变化")
        for i, item in enumerate(items):
            if item[0] in ("set", "note") and item[1] == args.path:
                items[i] = ["note", args.path, text]
                break
        else:
            items.append(["note", args.path, text])
    return save(args.dir, base_items, items)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="管理「命令」方案的补充词库 cmds.user.txt，不改动仓库安装的 cmds.txt")
    parser.add_argument("--dir", type=Path, default=Path.home() / "Library" / "Rime", help="Rime 用户目录")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出合并后的路径和注释（+ 表示补充词库新增或覆盖）")
    add = sub.add_parser("add", help="新增路径，不带注释")
    add.add_argument("path")
    rm = sub.add_parser("rm", help="删除路径及其注释")
    rm.add_argument("path")
    edit = sub.add_parser("edit", help="修改路径")
    edit.add_argument("path")
    edit.add_argument("-t", "--to", dest="new_path", help="新路径")
    note = sub.add_parser("note", help="给路径加注释，路径不存在时一并声明；--rm 删除补充词库里的注释")
    note.add_argument("path", help="路径，如 git log --oneline")
    note.add_argument("text", nargs="?", help="注释文字")
    note.add_argument("--rm", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    commands = {"list": command_list, "add": command_add, "rm": command_rm, "edit": command_edit, "note": command_note}
    try:
        return commands[args.cmd](args)
    except ValueError as exc:
        return die(str(exc))


if __name__ == "__main__":
    sys.exit(main())
