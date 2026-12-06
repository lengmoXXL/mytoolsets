#!/usr/bin/env python3
"""cmds 方案回归：仓库词库（cmds.txt + cmds.fig.txt）+ 补充词库，跑在真实 librime 上。"""
import os
import sys
from harness import REPO, Rime, make_user_dir

KEYS = {"Tab": 0xFF09, "Return": 0xFF0D, "BackSpace": 0xFF08, "space": 0x20}

USER = """# 补充词库
fd -H:包含隐藏文件（用户覆盖）
- git bisect start
mytool run <task>:要跑的任务
"""
CUSTOM = "patch:\n  schema_list:\n    - schema: rime_ice\n    - schema: cmds\n  menu/page_size: 1000\n"

d = make_user_dir({
    "cmds.txt": open(f"{REPO}/configs/rime/cmds.txt", encoding="utf-8").read(),
    "cmds.fig.txt": open(f"{REPO}/configs/rime/cmds.fig.txt", encoding="utf-8").read(),
    "cmds.user.txt": USER,
    "default.custom.yaml": CUSTOM,
})
r = Rime(d)
r.deploy()
r.select("cmds")

failed = []


def check(name, got, want):
    if got != want:
        failed.append(name)
        print(f"FAIL {name}\n  got  {got!r}\n  want {want!r}")


def reset():
    r.key(KEYS["Return"])
    r.commit()


def items(text):
    reset()
    r.type(text)
    return r.context()["candidates"]


def texts(text):
    return [t for t, _ in items(text) if t != text]


def notes(text):
    return dict(items(text))


def hints(text):
    return [c for t, c in items(text) if t == text]


# A 基础词库顺序在前，Fig 补充在后；注释以基础词库为准
check("A1 git c 前五", texts("git c")[:5], ["checkout", "cherry-pick", "clean", "clone", "commit"])
check("A2 git a 含 Fig 独有", [t in texts("git a") for t in ("add", "apply", "archive")], [True, True, True])
check("A3 基础注释优先", notes("git c")["cherry-pick"], "把某个提交应用到当前分支")
check("A4 裸声明挡住 Fig 注释", notes("git i")["init"], "")
# B 子命令后的选项与位置参数提示
check("B1 git commit 选项", texts("git commit ")[:3], ["-m", "--amend", "--no-edit"])
check("B2 git commit -m 注释", notes("git commit ")["-m"], "在命令行写提交消息")
check("B3 git commit 含 Fig 选项", "-a" in texts("git commit "), True)
check("B4 git commit 提示", hints("git commit "), ["<pathspec>"])
check("B5 位置参数后仍提示命令选项", ["-H" in texts("fd foo "), hints("fd foo ")], [True, ["<path> 搜索目录"]])
check("B6 子命令位置参数后选项", "--hard" in texts("git reset a "), True)
check("B7 参数提示排第一", [items("fd ")[0], items("git commit ")[1][0], items("git c")[0][0]], [("fd ", "<pattern> 文件名正则"), "-m", "checkout"])
# C 选项顺序任意
check("C1 find 两种顺序", set(texts("find . -type f -name x ")), set(texts("find . -name x -type f ")))
check("C2 find 已用选项不再提示", [t in texts("find . -type f -name x ") for t in ("-type", "-name")], [False, False])
check("C3 tcpdump 两种顺序", set(texts("tcpdump -nn -i eth0 port 80 ")), set(texts("tcpdump -i eth0 -nn port 80 ")))
KW = ("and", "or", "not", "host", "port")
check("C3a 表达式关键字", [t in texts("tcpdump port 80 ") for t in KW], [True] * 5)
check("C3b 运算符之后", [[t in texts(x) for t in KW] for x in ("tcpdump port 80 or ", "tcpdump host x or ")], [[True] * 5, [True] * 5])
check("C3c 原语和运算符可重复", [t in texts("tcpdump host a and host b or port 80 ") for t in KW], [True] * 5)
check("C3d 表达式提示", hints("tcpdump host a and host b "), ["<expr> 过滤表达式"])
check("C4 git commit 两种顺序", set(texts("git commit -m x --amend ")), set(texts("git commit --amend -m x ")))
# D 已用选项、可重复选项
check("D1 fd -H 不再提示", [t in texts("fd -H ") for t in ("-H", "--hidden")], [False, False])
check("D2 fd -t 可重复", [t in texts("fd -t f ") for t in ("-t", "--type")], [True, True])
check("D3 fd -t 的值", texts("fd -t ")[:5], ["f", "d", "l", "x", "e"])
check("D4 fd -t 值注释", notes("fd -t ")["f"], "普通文件")
check("D5 fd -t Fig 补充值", notes("fd -t ")["s"], "Socket")
check("D6 fd -t 提示", hints("fd -t "), ["<type> 类型"])
# E 互斥
check("E1 git branch -a", [t in texts("git branch -a ") for t in ("-r", "--remotes")], [False, False])
check("E2 find -H", [t in texts("find -H ") for t in ("-L", "-P")], [False, False])
check("E3 find -L", [t in texts("find -L ") for t in ("-H", "-P")], [False, False])
# F --opt=value
check("F1 内联值", texts("git archive --format=tar "), texts("git archive --format tar "))
# G 选项的多个值
check("G1 第二个值提示", hints("git config --get-color a "), ["<default>"])
check("G2 值结束后回到节点", "-l" in texts("git config --get-color a b "), True)
# H 可省略的值
check("H1 可省略值提示", hints("git blame --abbrev "), ["<n>"])
check("H2 可省略值同时给节点项", "-b" in texts("git blame --abbrev "), True)
check("H3 可省略值遇到选项", "-b" in texts("git blame --abbrev -b "), False)
check("H4 可省略值后位置参数", hints("git blame --abbrev -b "), ["<file> 要查看的文件"])
# I -- 之后不再补选项
check("I1 -- 之后", [t in texts("git checkout -- ") for t in ("-b", "--quiet", "--")], [False, False, False])
# J 可重复的位置参数
check("J1 git reset 可重复", texts("git reset a b c "), texts("git reset a "))
check("J2 fd path 可重复", hints("fd foo bar baz "), ["<path> 搜索目录"])
# K 占位符名字以先写的为准
check("K1 git clone", hints("git clone "), ["<url> 仓库地址"])
check("K2 grep", hints("grep "), ["<pattern> 模式"])
# L 未知命令自由输入
check("L1 未知命令无候选", items("git zz bar"), [])
reset()
r.type("git zz bar")
r.key(KEYS["Return"])
check("L2 回车原样提交", r.commit(), "git zz bar")
# M 补充词库：覆盖注释、删除路径、新增路径
check("M1 用户覆盖注释", notes("fd ")["-H"], "包含隐藏文件（用户覆盖）")
check("M2 用户删除路径", "start" in texts("git bisect "), False)
check("M3 用户新增路径", texts("mytool "), ["run"])
check("M4 用户新增提示", hints("mytool run "), ["<task> 要跑的任务"])
check("M5 用户删除整棵子树", items("git bisect start "), [])
# N 补充词库改动后下一次按键生效
with open(os.path.join(d, "cmds.user.txt"), "w", encoding="utf-8") as f:
    f.write("- fd -H\nmytool walk:散步\n")
check("N1 即时生效", texts("mytool "), ["walk"])
check("N2 按别名删除选项", [t in texts("fd ") for t in ("-H", "--hidden")], [False, False])
with open(os.path.join(d, "cmds.user.txt"), "w", encoding="utf-8") as f:
    f.write("- fd -H\nfd -H:回来了\n")
check("N3 删除后重新声明", notes("fd ")["-H"], "回来了")
# N4 可变值槽：吸收多个 token，遇到选项结束
with open(os.path.join(d, "cmds.user.txt"), "w", encoding="utf-8") as f:
    f.write("mytool -v:详细\nmytool -F=<expr...>:表达式\n")
check("N4 可变值槽吸收多个 token", items("mytool -F x y "), [("mytool -F x y ", "<expr> 表达式")])
check("N5 可变值槽遇到选项结束", [items("mytool -F x y -v "), items("mytool -F x -v ")], [[], []])
# O 按键
reset()
r.type("git commit -m ")
r.key(KEYS["space"])
check("O1 只有提示时空格上屏", r.commit(), "git commit -m ")
reset()
r.type("fd -t ")
r.key(KEYS["space"])
check("O2 有候选时空格是输入", r.context()["preedit"], "fd -t  ")
reset()
r.type("git c")
cycle = []
for _ in range(7):
    r.key(KEYS["Tab"])
    cycle.append(r.context()["preedit"])
check("O3 Tab 循环", cycle, ["git checkout", "git cherry-pick", "git clean", "git clone", "git commit", "git config", "git checkout"])
reset()
r.type("git commi")
r.key(KEYS["BackSpace"])
check("O4 BackSpace", r.context()["preedit"], "git comm")
# P 雾凇拼音不受影响
reset()
r.select("rime_ice")
r.type("nihao")
check("P1 rime_ice", r.context()["candidates"][0][0], "你好")

print("FAIL" if failed else "PASS", len(failed), "failed:", failed)
sys.exit(1 if failed else 0)
