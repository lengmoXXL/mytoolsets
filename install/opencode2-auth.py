#!/usr/bin/env python3
# sync: skip
"""把 configs/opencode2/auth.json 里的凭据导入 OpenCode，密钥从 .secrets 解析。

模板的 key 是 ${provider} 引用，对应 .secrets/ai-providers.json 里的名字。OpenCode 的凭据
存在自己的库里（不是 JSON 文件），所以走 `opencode auth import`；同一 id 重复导入会被跳过，
所以每次先 `auth logout` 再导入，密钥改动才会生效。需要时手动执行：

    python3 install/opencode2-auth.py --update

卸载（退出模板列出的账号，保留其余凭据）：

    python3 install/opencode2-auth.py --remove
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

BIN = Path.home() / ".local" / "bin" / "opencode2"
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "configs" / "opencode2" / "auth.json"
UPDATE = "--update" in sys.argv


def fail(message: str) -> int:
    print(f"错误: {message}", file=sys.stderr)
    return 1


def load_template() -> dict[str, dict[str, str]]:
    with SOURCE.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(BIN), *args], capture_output=True, text=True, encoding="utf-8")


def logout(integration: str) -> None:
    # logout 的签名是 <integrationID> <凭据 id>；导入时凭据 id 就取 integrationID，所以两个参数相同
    run("auth", "logout", integration, integration)


def remove() -> int:
    template = load_template()
    print(f"将退出: {', '.join(sorted(template))}")
    try:
        answer = input("确认退出以上账号? [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        print("已取消")
        return 0
    for integration in template:
        logout(integration)
        print(f"已退出: {integration}")
    return 0


def main() -> int:
    if not BIN.exists():
        return fail(f"OpenCode 未安装: {BIN}（先运行 install/opencode2.sh）")
    try:
        if "--remove" in sys.argv[1:]:
            return remove()
        secrets_path = subprocess.check_output(
            [str(ROOT / "tools" / "secrets.sh"), "ls"], text=True
        ).strip()
        with open(secrets_path, encoding="utf-8") as fh:
            api_keys = json.load(fh)
        template = load_template()

        entries = []
        for integration, entry in template.items():
            reference = entry["key"]
            if not reference.startswith("${") or not reference.endswith("}"):
                raise ValueError(f"{integration}: key 必须是 ${{provider}} 引用")
            name = reference[2:-1]
            key = api_keys.get(name)
            if not isinstance(key, str) or not key:
                raise ValueError(f"{integration}: 缺少 API key {name}")
            entries.append(
                {
                    "id": integration,
                    "integrationID": integration,
                    "label": entry.get("label", integration),
                    "active": True,
                    "value": {"type": "key", "key": key},
                }
            )

        print(f"将导入: {', '.join(sorted(template))}")
        if UPDATE:
            try:
                answer = input("应用以上变更? [y/N] ")
            except EOFError:
                answer = ""
            if answer.strip().lower() not in ("y", "yes"):
                print("已取消")
                return 0

        for integration in template:
            logout(integration)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
            json.dump(entries, fh, ensure_ascii=False)
            path = fh.name
        try:
            result = run("auth", "import", path)
        finally:
            Path(path).unlink(missing_ok=True)
        if result.returncode != 0:
            return fail((result.stderr or result.stdout).strip())
        print(result.stdout.strip())
        return 0
    except (KeyError, OSError, TypeError, json.JSONDecodeError, ValueError) as exc:
        return fail(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
