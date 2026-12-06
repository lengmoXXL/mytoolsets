#!/usr/bin/env bash
# tools/cmds.py 沙箱测试：只写沙箱目录里的 cmds.user.txt
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BOX="$(mktemp -d /tmp/cmds-sandbox.XXXXXX)"
trap 'rm -rf "$BOX"' EXIT
cp "$REPO/configs/rime/cmds.txt" "$BOX/cmds.txt"
cp "$REPO/configs/rime/cmds.fig.txt" "$BOX/cmds.fig.txt"
fails=0

run() { python3 "$REPO/tools/cmds.py" --dir "$BOX" "$@"; }
check() { # name expected actual
    if [[ "$2" != "$3" ]]; then
        echo "FAIL $1"
        echo "  expected: $2"
        echo "  actual:   $3"
        fails=$((fails + 1))
    fi
}

check_match() { # name pattern actual
    [[ "$3" == $2 ]] || check "$1" "$2" "$3"
}
user() { cat "$BOX/cmds.user.txt" 2>/dev/null || echo "<missing>"; }

# 表头：补充词库不存在时由 note 创建
out="$(run note "git log --oneline" "单行")"
check "note 新建表头" "# 命令词库补充（tools/cmds.py 维护）：路径 声明；路径:注释 声明并标注最后一个 token；- 路径 删除该路径及其下的所有路径
git log --oneline:单行" "$(user)"
check_match "note 写文件提示" "已更新 $BOX/cmds.user.txt，合并后共 * 条，下次输入即生效" "$out"
# list：+ 标记补充词库新增或覆盖
check "list 标记覆盖" "+ git log --oneline:单行" "$(run list | grep -x '+ git log --oneline:单行')"
check "list 标记未改" "  git commit -m:在命令行写提交消息" "$(run list | grep 'git commit -m:')"
check "list 含 Fig 词库" "  git archive --format:Archive format" "$(run list | grep 'git archive --format:')"

# note：已有 user set 项就地升级为 note
run add "mytool run" >/dev/null
run note "mytool run" "运行" >/dev/null
check "note 升级 set" "mytool run:运行" "$(user | tail -1)"

# rm：Fig 词库的别名按任一名字删除，基础词库的路径写删除行
run rm "fd --hidden" >/dev/null
check "rm 别名写删除行" "- fd --hidden" "$(user | tail -1)"
check "rm 后 list 不含别名" "" "$(run list | grep 'fd -H|--hidden')"
run rm "git bisect start" >/dev/null
check "rm 子树后 list 不含子命令" "" "$(run list | grep '^  git bisect start')"
check "rm 子树后 list 不含子路径" "" "$(run list | grep '^  git bisect start ')"

# rm：只存在于补充词库的路径直接删掉，不留删除行
run add "mytool run <task>" >/dev/null
run rm "mytool run" >/dev/null
check "rm 用户路径" "" "$(user | grep mytool)"

# edit：改补充词库里的路径
run note "mytool walk" "散步" >/dev/null
run edit "mytool walk" -t "mytool stroll" >/dev/null
check "edit 用户路径" "mytool stroll:散步" "$(user | tail -1)"

# 校验：错误文案
check "空路径" "错误: 路径为空" "$(run add "" 2>&1)"
check "冒号" "错误: 路径含冒号，会和注释混淆" "$(run add "git log:oneline" 2>&1)"
check "井号" "错误: 路径以 # 开头，会和注释行混淆" "$(run add "#git" 2>&1)"
check "多余空格" "错误: 路径首尾或中间有多余空格" "$(run add "git  log" 2>&1)"
check "占位符开头" "错误: 路径必须以命令名字面量开头" "$(run add "<name> x" 2>&1)"
check "半截占位符" "错误: 非法 token: '<msg'（只能是可打印 ASCII，不含空格和尖括号）" "$(run add "git commit -m <msg" 2>&1)"
check "注释含冒号" "错误: 注释不能含冒号" "$(run note "git status" "a:b" 2>&1)"
check "已存在" "错误: 已存在: git commit -m（用 note 加注释，用 rm 删除）" "$(run add "git commit -m" 2>&1)"
check "已存在（别名）" "错误: 已存在: fd -H（用 note 加注释，用 rm 删除）" "$(run add "fd -H" 2>&1)"
check "不存在" "错误: 不存在: git nope" "$(run rm "git nope" 2>&1)"
check "edit 前缀不是一条声明" "错误: 不存在: git" "$(run edit "git" -t "g" 2>&1)"
check "没有变化" "错误: 没有变化" "$(run note "git status --short" "精简状态" 2>&1)"

# 新语法的合法路径
run add "mytool -t=<type>" >/dev/null
run add "mytool -v|--verbose*" >/dev/null
run add "mytool <path...>" >/dev/null
run add "mytool -o=<a>=<b>?" >/dev/null
check "新语法可写入" "mytool -o=<a>=<b>?" "$(user | tail -1)"

# 原始注释行和空行保留
printf '# 自定义注释\n\n' > "$BOX/cmds.user.txt"
run add "mytool run" >/dev/null
check "保留注释和空行" "# 自定义注释

mytool run" "$(user)"

# 原子写入：不留临时文件
check "无临时文件" "" "$(ls "$BOX" | grep '\.tmp$')"

if [[ $fails -eq 0 ]]; then echo "PASS"; else echo "$fails failed"; exit 1; fi
