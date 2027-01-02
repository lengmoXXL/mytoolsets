#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../tools" && pwd)/common.sh"

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
src="$root/skills/doc-writing"
dest_root="${AGENTS_HOME:-$HOME/.agents}/skills"
dest="$dest_root/doc-writing"
legacy_attention="$dest_root/attention-report"
legacy_code_report="$dest_root/code-report"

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

if [[ "$REMOVE" == "1" ]]; then
  confirm_remove "doc-writing skill（含旧 attention-report、code-report）" || exit 0
  remove_dir "$dest"
  remove_dir "$legacy_attention"
  remove_dir "$legacy_code_report"
  exit 0
fi

if [[ ! -f "$src/SKILL.md" ]]; then
  echo "Missing skill source: $src" >&2
  exit 1
fi

if [[ "$UPDATE" == "1" && ! -d "$dest" && ! -d "$legacy_attention" && ! -d "$legacy_code_report" ]]; then
  echo "未安装，跳过: $dest"
  exit 0
fi

if ! command -v rsync >/dev/null; then
  echo "Error: rsync is required" >&2
  exit 1
fi

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
stage_skill "$src" "$stage"

if [[ "$UPDATE" == "1" ]]; then
  if [[ -d "$dest" ]]; then
    changes="$(rsync -nai --delete "$stage/" "$dest/")"
    if [[ -z "$changes" && ! -d "$legacy_attention" && ! -d "$legacy_code_report" ]]; then
      echo "已是最新: $dest"
      exit 0
    fi
    if [[ -n "$changes" ]]; then
      echo "$changes"
    fi
  fi
  if [[ -d "$legacy_attention" || -d "$legacy_code_report" ]]; then
    confirm_update "doc-writing skill（迁移旧 attention-report / code-report）" || exit 0
  else
    confirm_update "doc-writing skill" || exit 0
  fi
fi

mkdir -p "$dest"
rsync -ai --delete "$stage/" "$dest/"

echo "Installed doc-writing to $dest"
remove_dir "$legacy_attention"
remove_dir "$legacy_code_report"
