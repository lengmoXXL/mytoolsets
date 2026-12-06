#!/usr/bin/env python3

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

BASE_NAME = "cmds.txt"
FIG_NAME = "cmds.fig.txt"
USER_NAME = "cmds.user.txt"
HEADER = "# 命令词库补充（tools/cmds.py 维护）：路径 声明；路径:注释 声明并标注最后一个 token；- 路径 删除该路径及其下的所有路径"
NOTE = re.compile(r"^(.*):([^:]+)$")
DELETE = re.compile(r"^- (.+)$")
PLACEHOLDER = re.compile(r"<([A-Za-z_][A-Za-z0-9_]*)(\.\.\.)?>")
LITERAL = re.compile(r"[!-~]+")
# 已安装词库的注释优先级，与 configs/rime/lua/cmds.lua 的 FILES 一致；补充词库优先级最高，由 merge 直接覆盖
PRIOS = {BASE_NAME: 2, FIG_NAME: 1}


def die(message: str) -> int:
    print(f"错误: {message}", file=sys.stderr)
    return 1


def is_option(token: str) -> bool:
    return token.startswith("-") and len(token) > 1


def bad_token(token: str) -> str | None:
    """token 是占位符，或不含尖括号的可打印 ASCII；选项的值可以是占位符。"""
    bad = f"非法 token: {token!r}（只能是可打印 ASCII，不含空格和尖括号）"
    if PLACEHOLDER.fullmatch(token):
        return None
    if not LITERAL.fullmatch(token):
        return bad
    if "<" not in token and ">" not in token:
        return None
    if is_option(token):
        names, _, values = token.partition("=")
        parts = [names, *(value.removesuffix("?") for value in values.split("="))]
        if all("<" not in part and ">" not in part or PLACEHOLDER.fullmatch(part) for part in parts):
            return None
    return bad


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
        if i == 0 and PLACEHOLDER.fullmatch(token):
            return "路径必须以命令名字面量开头"
        error = bad_token(token)
        if error:
            return error
    return None


def same_token(token: str, declared: str) -> bool:
    """删除和查重按 token 前缀匹配：别名按任一名字算，选项按名字算（不管带不带值）。"""
    names = re.sub(r"!\{.*?\}", "", declared.partition("=")[0])
    return token in re.sub(r"[*^]+$", "", names).split("|")


def covers(prefix: str, path: str) -> bool:
    tokens, declared = prefix.split(" "), path.split(" ")
    return len(tokens) <= len(declared) and all(map(same_token, tokens, declared))


def declared_under(prefix: str, state: dict[str, str | None]) -> bool:
    return any(covers(prefix, path) for path in state)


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


def merge(installed: dict[str, str | None], items: list[list[str]]) -> dict[str, str | None]:
    """在已安装词库上叠加补充词库：注释覆盖旧注释，无注释的声明不抹掉已有注释，删除行去掉该路径及其下的所有路径。"""
    state = dict(installed)
    for kind, first, second in items:
        if kind == "del":
            for path in [path for path in state if covers(first, path)]:
                del state[path]
        elif kind == "note":
            state[first] = second
        elif kind == "set":
            state.setdefault(first, None)
    return state


def load_state(directory: Path) -> tuple[dict[str, str | None], list[list[str]]]:
    """已安装词库（基础 + Fig）合并后的路径和注释，以及补充词库的条目；补充词库不存在时返回带表头的空条目。

    声明把优先级抬到不低于它的文件，注释只在不低于当前优先级时写入（与引擎的 declare 同一规则）。
    """
    base_path = directory / BASE_NAME
    if not base_path.exists():
        raise ValueError(f"找不到基础词库 {base_path}")
    installed: dict[str, str | None] = {}
    prios: dict[str, int] = {}
    for name in (BASE_NAME, FIG_NAME):
        for kind, first, second in read_items(directory / name):
            if kind not in ("note", "set"):
                continue
            prios[first] = max(prios.get(first, 0), PRIOS[name])
            installed.setdefault(first, None)
            if second and PRIOS[name] >= prios[first]:
                installed[first] = second
    return installed, read_items(directory / USER_NAME) or [["raw", HEADER, ""]]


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


def save(directory: Path, installed: dict[str, str | None], items: list[list[str]]) -> int:
    path = directory / USER_NAME
    write_user(path, items)
    print(f"已更新 {path}，合并后共 {len(merge(installed, items))} 条，下次输入即生效")
    return 0


def command_list(args: argparse.Namespace) -> int:
    installed, items = load_state(args.dir)
    for path, note in merge(installed, items).items():
        mark = "+" if path not in installed or installed[path] != note else " "
        print(f"{mark} {path}:{note}" if note else f"{mark} {path}")
    return 0


def command_add(args: argparse.Namespace) -> int:
    installed, items = load_state(args.dir)
    error = validate_path(args.path)
    if error:
        return die(error)
    if declared_under(args.path, merge(installed, items)):
        return die(f"已存在: {args.path}（用 note 加注释，用 rm 删除）")
    items.append(["set", args.path, ""])
    return save(args.dir, installed, items)


def command_rm(args: argparse.Namespace) -> int:
    installed, items = load_state(args.dir)
    if not declared_under(args.path, merge(installed, items)):
        return die(f"不存在: {args.path}")
    items = [item for item in items if not (item[0] in ("set", "note") and covers(args.path, item[1]))]
    if declared_under(args.path, installed):
        items.append(["del", args.path, ""])
    return save(args.dir, installed, items)


def command_edit(args: argparse.Namespace) -> int:
    installed, items = load_state(args.dir)
    merged = merge(installed, items)
    old = args.path
    if old not in merged:
        return die(f"不存在: {old}")
    new = args.new_path or old
    if new == old:
        return die("没有变化")
    error = validate_path(new)
    if error:
        return die(error)
    if declared_under(new, merged):
        return die(f"已存在: {new}")
    items = [item for item in items if not (item[0] in ("set", "note") and item[1] == old)]
    if old in installed:
        items.append(["del", old, ""])
    note = merged[old]
    items.append(["note", new, note] if note else ["set", new, ""])
    return save(args.dir, installed, items)


def command_note(args: argparse.Namespace) -> int:
    installed, items = load_state(args.dir)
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
        if merge(installed, items).get(args.path) == text:
            return die("没有变化")
        for i, item in enumerate(items):
            if item[0] in ("set", "note") and item[1] == args.path:
                items[i] = ["note", args.path, text]
                break
        else:
            items.append(["note", args.path, text])
    return save(args.dir, installed, items)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="管理「命令」方案的补充词库 cmds.user.txt，不改动仓库安装的 cmds.txt / cmds.fig.txt")
    parser.add_argument("--dir", type=Path, default=Path.home() / "Library" / "Rime", help="Rime 用户目录")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出合并后的路径和注释（+ 表示补充词库新增或覆盖）")
    add = sub.add_parser("add", help="新增路径，不带注释")
    add.add_argument("path")
    rm = sub.add_parser("rm", help="删除路径及其下的所有路径")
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
