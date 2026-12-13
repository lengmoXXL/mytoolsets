#!/usr/bin/env bash
# 共享 refine skill：装到 ~/.agents/skills/refine（opencode/codex/pi 都发现该目录），
# 并清理各 agent 下的旧副本；--remove 连旧副本一起卸载
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../tools" && pwd)/common.sh"

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
src="$root/skills/refine"
dest="${AGENTS_HOME:-$HOME/.agents}/skills/refine"
legacy_opencode="$HOME/.config/opencode/skills/refine"
legacy_codex="$HOME/.codex/skills/refine"
legacy_pi="$HOME/.pi/agent/skills/refine"

UPDATE=0
REMOVE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --remove) REMOVE=1 ;;
    --update) UPDATE=1 ;;
    *) echo "未知参数: $1" >&2; exit 1 ;;
  esac
  shift
done

remove_legacy() {
  remove_dir "$legacy_opencode"
  remove_dir "$legacy_codex"
  remove_dir "$legacy_pi"
}

if [[ "$REMOVE" == "1" ]]; then
  confirm_remove "refine skill（含各 agent 旧副本）" || exit 0
  remove_dir "$dest"
  remove_legacy
  exit 0
fi

if [[ ! -f "$src/SKILL.md" ]]; then
  echo "Missing skill source: $src" >&2
  exit 1
fi

if [[ "$UPDATE" == "1" && ! -d "$dest" ]]; then
  echo "未安装，跳过: $dest"
  exit 0
fi

if ! command -v rsync >/dev/null; then
  echo "Error: rsync is required" >&2
  exit 1
fi

if [[ "$UPDATE" == "1" ]]; then
  changes="$(rsync -nai --delete "$src/" "$dest/")"
  legacy_present=0
  for dir in "$legacy_opencode" "$legacy_codex" "$legacy_pi"; do
    [[ -d "$dir" ]] && legacy_present=1
  done
  if [[ -z "$changes" && "$legacy_present" == "0" ]]; then
    echo "已是最新: $dest"
    exit 0
  fi
  echo "$changes"
  confirm_update "refine skill（共享安装并清理各 agent 旧副本）" || exit 0
fi

mkdir -p "$dest"
rsync -ai --delete "$src/" "$dest/"
echo "Installed refine to $dest"
remove_legacy