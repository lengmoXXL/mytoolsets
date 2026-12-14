#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../tools" && pwd)/common.sh"

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
src="$root/skills/code-style"
dest_root="${AGENTS_HOME:-$HOME/.agents}/skills"
dest="$dest_root/code-style"
legacy_skills=(product-style style-check doc-style)

remove_legacy_skills() {
  for legacy in "${legacy_skills[@]}"; do
    remove_dir "$dest_root/$legacy"
  done
}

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
  confirm_remove "code-style skill" || exit 0
  remove_dir "$dest"
  remove_legacy_skills
  exit 0
fi

if [[ ! -f "$src/SKILL.md" ]]; then
  echo "Missing skill source: $src" >&2
  exit 1
fi

if [[ "$UPDATE" == "1" && ! -d "$dest" ]]; then
  echo "未安装，跳过: $dest"
  remove_legacy_skills
  exit 0
fi

if ! command -v rsync >/dev/null; then
  echo "Error: rsync is required" >&2
  exit 1
fi

mkdir -p "$dest"
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
rsync -a --exclude=/tests/ "$src/" "$stage/"
grep -vE '^</?block([[:space:]]+[^>]*)?>[[:space:]]*$' "$stage/SKILL.md" > "$stage/SKILL.md.clean"
mv "$stage/SKILL.md.clean" "$stage/SKILL.md"
touch -r "$src/SKILL.md" "$stage/SKILL.md"
touch -r "$src" "$stage"
if [[ "$UPDATE" == "1" ]]; then
    changes="$(rsync -nai --delete "$stage/" "$dest/")"
    if [[ -z "$changes" ]]; then
        echo "已是最新: $dest"
        remove_legacy_skills
        exit 0
    fi
    echo "$changes"
    confirm_update "code-style skill" || exit 0
fi
rsync -ai --delete "$stage/" "$dest/"

echo "Installed code-style to $dest"
remove_legacy_skills
