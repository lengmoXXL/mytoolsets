#!/usr/bin/env python3
"""管理 Rime 用户词典（缺省 rime_ice）：列出、导出、新增或抬高词频、删除。
用户词典是 LevelDB，Squirrel 运行时被锁，所以每次操作都先退出 Squirrel，操作完再把它启动回来。"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MANAGER = "/Library/Input Methods/Squirrel.app/Contents/MacOS/rime_dict_manager"
RIME_DIR = Path.home() / "Library" / "Rime"
DEFAULT_DICT = "rime_ice"
CODE = re.compile(r"[a-z]+( [a-z]+)*")
ATTEMPTS = 5


def die(message: str) -> int:
    print(f"错误: {message}", file=sys.stderr)
    return 1


def manager(*args: str) -> str:
    # rime_dict_manager 只认当前目录下的 *.userdb
    result = subprocess.run([MANAGER, *args], capture_output=True, text=True, encoding="utf-8", cwd=RIME_DIR)
    if result.returncode != 0:
        raise ValueError((result.stderr or result.stdout).strip() or f"rime_dict_manager {' '.join(args)} 失败")
    return result.stdout


def squirrel_running() -> bool:
    return subprocess.run(["pgrep", "-x", "Squirrel"], capture_output=True).returncode == 0


def stop_squirrel() -> None:
    subprocess.run(["killall", "Squirrel"], capture_output=True)
    for _ in range(50):
        if not squirrel_running():
            return
        time.sleep(0.1)
    raise ValueError("Squirrel 没有退出")


def export_text(dict_name: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "export.txt"
        manager("-e", dict_name, str(path))
        return path.read_text(encoding="utf-8")


def entries(text: str) -> list[tuple[str, str, int]]:
    rows = []
    for line in text.splitlines():
        row = line.split("\t")
        if not line.startswith("#") and len(row) == 3:
            rows.append((row[0], row[1], int(row[2])))
    return rows


def find(dict_name: str, word: str, code: str) -> int | None:
    for entry in entries(export_text(dict_name)):
        if entry[:2] == (word, code):
            return entry[2]
    return None


def write(dict_name: str, word: str, code: str, count: int) -> None:
    """导入一条：次数为正是新增或抬高（取最大值），为负是删除。"""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "import.txt"
        path.write_text(f"{word}\t{code}\t{count}\n", encoding="utf-8")
        manager("-i", dict_name, str(path))


def command_list(args: argparse.Namespace) -> int:
    matched = [row for row in entries(export_text(args.dict)) if args.keyword is None or args.keyword in row[0] or args.keyword in row[1]]
    stop = args.offset + args.limit if args.limit else None
    for word, code, count in matched[args.offset : stop]:
        print(f"{word}\t{code}\t{count}")
    return 0


def command_query(args: argparse.Namespace) -> int:
    for word, code, count in entries(export_text(args.dict)):
        if code == args.code:
            print(f"{word}\t{code}\t{count}")
    return 0


def command_export(args: argparse.Namespace) -> int:
    text = export_text(args.dict)
    if args.file is None:
        sys.stdout.write(text)
    else:
        Path(args.file).write_text(text, encoding="utf-8")
        print(f"已导出到 {args.file}")
    return 0


def command_add(args: argparse.Namespace) -> int:
    old = find(args.dict, args.word, args.code)
    write(args.dict, args.word, args.code, args.count)
    new = max(old or 0, args.count)
    print(f"{args.word}\t{args.code}\t词频 {old} -> {new}" if old else f"{args.word}\t{args.code}\t新增，词频 {new}")
    return 0


def command_remove(args: argparse.Namespace) -> int:
    if find(args.dict, args.word, args.code) is None:
        return die(f"不存在: {args.word} {args.code}")
    write(args.dict, args.word, args.code, -1)
    print(f"已删除: {args.word}\t{args.code}")
    return 0


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("必须是不小于 1 的整数")
    return value


def offset_int(text: str) -> int:
    value = int(text)
    if value < 0:
        raise argparse.ArgumentTypeError("offset 不能是负数")
    return value


def validate(args: argparse.Namespace) -> str | None:
    if args.cmd not in ("add", "remove", "query"):
        return None
    if args.cmd != "query" and (not args.word or "\t" in args.word or "\n" in args.word):
        return "词条不能为空，也不能含 Tab 或换行"
    if not CODE.fullmatch(args.code):
        return f"非法拼音: {args.code!r}（只能是小写字母，音节之间用空格分隔）"
    return None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="管理 Rime 用户词典：列出、按拼音查询、导出、新增或抬高词频、删除；操作时自动退出并重启 Squirrel")
    parser.add_argument("--dict", default=DEFAULT_DICT, help="用户词典名，缺省 rime_ice")
    sub = parser.add_subparsers(dest="cmd", required=True)
    lst = sub.add_parser("list", help="列出词条：词、拼音、上屏次数")
    lst.add_argument("keyword", nargs="?", help="只列出词或拼音里含这个关键词的词条")
    lst.add_argument("--limit", type=positive_int, help="最多显示几条")
    lst.add_argument("--offset", type=offset_int, default=0, help="跳过前几条")
    lst.set_defaults(func=command_list)
    qry = sub.add_parser("query", help="列出该拼音下的全部词条")
    qry.add_argument("code", help="拼音，音节之间用空格分隔")
    qry.set_defaults(func=command_query)
    exp = sub.add_parser("export", help="导出成文本（词<Tab>拼音<Tab>次数），缺省写到标准输出")
    exp.add_argument("file", nargs="?", help="导出文件")
    exp.set_defaults(func=command_export)
    add = sub.add_parser("add", help="新增词条，或把词频抬到指定次数")
    add.add_argument("word")
    add.add_argument("code", help="拼音，音节之间用空格分隔")
    add.add_argument("count", nargs="?", type=positive_int, default=1, help="上屏次数，缺省 1；只能抬高")
    add.set_defaults(func=command_add)
    rm = sub.add_parser("remove", help="删除词条")
    rm.add_argument("word")
    rm.add_argument("code")
    rm.set_defaults(func=command_remove)
    return parser.parse_args()


def run(args: argparse.Namespace) -> int:
    """退出 Squirrel 后操作词典；系统把 Squirrel 重新拉起、词典又被锁住时重试。"""
    for _ in range(ATTEMPTS):
        stop_squirrel()
        try:
            return args.func(args)
        except ValueError as exc:
            if "Error opening db" not in str(exc):
                raise
    raise ValueError(f"词典被锁，重试 {ATTEMPTS} 次仍失败")


def main() -> int:
    args = parse_args()
    error = validate(args)
    if error:
        return die(error)
    names = manager("-l").split()
    if args.dict not in names:
        return die(f"没有这个用户词典: {args.dict}（现有: {' '.join(names) or '无'}）")
    was_running = squirrel_running()
    try:
        return run(args)
    except ValueError as exc:
        return die(str(exc))
    finally:
        if was_running:
            subprocess.run(["open", "-a", "Squirrel"], capture_output=True)


if __name__ == "__main__":
    sys.exit(main())
